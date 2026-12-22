"""
Dependency-free fixed-width text renderer for the on-chart panel (MT5 panel analogue).

This is the *presentation* layer a UI consumes: it takes an already-decided state and
lays it out as monospaced ASCII. It performs no measurement, no inference and no
formatting of strategy logic — it only renders.

The one invariant the whole module exists to guarantee: every returned line is EXACTLY
`width` characters. Anything too long is truncated with an ASCII ellipsis ('...'),
anything too short is padded, and a missing/None metric renders the literal
'NOT MEASURED'. A monospace panel whose lines can differ in length is unusable on a
terminal chart, because one long label shifts every border below it.

Hermetic and stdlib only.
"""
from __future__ import annotations

from typing import List, Mapping, Sequence, Tuple, Union

NOT_MEASURED = "NOT MEASURED"
_ELLIPSIS = "..."
_CORNER = "+"
_H = "-"
_V = "|"

# A row may be given as (label, key) or as a bare key/label string.
RowSpec = Union[str, Tuple[str, str]]


def _format_value(value: object) -> str:
    """Render a metric value as text. None (missing) is the explicit NOT MEASURED."""
    if value is None:
        return NOT_MEASURED
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return "{0:.2f}".format(value)
    return str(value)


def _ellipsize(text: str, width: int) -> str:
    """Return `text` cut to at most `width` chars, ending in '...' when it had to shrink."""
    if width <= 0:
        return ""
    if len(text) <= width:
        return text
    if width <= len(_ELLIPSIS):
        return text[:width]
    return text[: width - len(_ELLIPSIS)] + _ELLIPSIS


def _fit(text: str, width: int) -> str:
    """Exactly `width` characters: truncate with an ellipsis, else pad on the right."""
    text = _ellipsize(text, width)
    return text + " " * (width - len(text))


def _fit_left(text: str, width: int) -> str:
    """Exactly `width` characters, padding on the LEFT (right-aligned numbers)."""
    text = _ellipsize(text, width)
    return " " * (width - len(text)) + text


def _border(width: int) -> str:
    return _CORNER + _H * (width - 2) + _CORNER


def _interior_line(interior: str, width: int) -> str:
    """Wrap an already-exact-width interior in the vertical borders."""
    return _V + interior + _V


def _metric_interior(label: str, value: str, inner: int) -> str:
    """Left-aligned label, right-aligned value, padded to exactly `inner` chars."""
    if inner <= 0:
        return ""
    if len(value) >= inner:
        # No room for the label: show as much of the value as fits.
        return _fit(value, inner)
    label_space = inner - len(value) - 1  # at least one separating space
    lab = _ellipsize(label, label_space) if label_space > 0 else ""
    gap = inner - len(lab) - len(value)
    return lab + " " * gap + value


def _centered(text: str, width: int) -> str:
    text = _ellipsize(text, width)
    left = (width - len(text)) // 2
    return " " * left + text + " " * (width - len(text) - left)


def _row_specs(rows: Sequence[RowSpec]) -> List[Tuple[str, str]]:
    specs: List[Tuple[str, str]] = []
    for row in rows:
        if isinstance(row, (tuple, list)) and len(row) >= 2:
            label, key = row[0], row[1]
        elif isinstance(row, (tuple, list)) and len(row) == 1:
            label = key = row[0]
        else:
            label = key = row
        specs.append((str(label), str(key)))
    return specs


def render_panel(
    state: Mapping[str, object],
    rows: Sequence[RowSpec],
    width: int,
) -> List[str]:
    """
    Render a bordered metric panel as fixed-width lines.

    `state` is a mapping of metric key -> value (a None or missing value is NOT MEASURED).
    `rows` selects which metrics to show, as (label, key) pairs or bare keys. Every line in
    the result is exactly `width` characters.
    """
    width = max(2, int(width))
    inner = width - 2
    title = str(state.get("title", "PANEL")) if isinstance(state, Mapping) else "PANEL"

    lines: List[str] = [_border(width)]
    if inner > 0:
        lines.append(_interior_line(_centered(title, inner), width))
        lines.append(_border(width))
        for label, key in _row_specs(rows):
            value = _format_value(state.get(key) if isinstance(state, Mapping) else None)
            lines.append(_interior_line(_metric_interior(label, value, inner), width))
    lines.append(_border(width))
    return lines


def _column_widths(n_columns: int, width: int) -> List[int]:
    """Split the interior evenly across columns, handing the remainder to the leftmost."""
    avail = width - (n_columns + 1)  # n+1 border characters
    base = avail // n_columns
    extra = avail % n_columns
    return [base + (1 if i < extra else 0) for i in range(n_columns)]


def render_table(
    rows: Sequence[Sequence[object]],
    columns: Sequence[str],
    width: int,
) -> List[str]:
    """
    Render a bordered table as fixed-width lines.

    `columns` are the header labels; each row is a sequence of cells (a None cell is
    NOT MEASURED). Every line in the result is exactly `width` characters.
    """
    width = max(2, int(width))
    headers = [str(c) for c in columns]
    n = len(headers) or 1
    if not headers:
        headers = [""]
    col_widths = _column_widths(n, width)

    def _line(cells: Sequence[str]) -> str:
        padded = [_fit(cells[i] if i < len(cells) else "", col_widths[i]) for i in range(n)]
        return _V + _V.join(padded) + _V

    def _rule() -> str:
        return _CORNER + _CORNER.join(_H * w for w in col_widths) + _CORNER

    lines: List[str] = [_rule(), _line(headers), _rule()]
    for row in rows:
        cells = [_format_value(cell) for cell in row]
        lines.append(_line(cells))
    lines.append(_rule())
    return lines


def render_text(lines: Sequence[str]) -> str:
    """Join fixed-width lines into a single newline-terminated block for a text surface."""
    return "\n".join(lines) + "\n"
