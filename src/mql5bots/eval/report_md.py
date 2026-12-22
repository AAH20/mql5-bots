"""Markdown report rendering.

A metric that is None means NOT MEASURED and renders an EXPLICIT token. It is never
printed as 0, and never as a bare 'n/a' that a reader could mistake for a number.
"""
from __future__ import annotations
from typing import Any, Dict, Optional, Sequence

NOT_MEASURED = "NOT MEASURED"


def _fmt(value: Any) -> str:
    if value is None:
        return NOT_MEASURED
    if isinstance(value, str):
        return value
    return "%.4f" % value


def render_metrics_md(metrics: Dict[str, Optional[float]], title: str) -> str:
    lines = ["# %s" % title, "", "| metric | value |", "|---|---|"]
    for name in sorted(metrics):
        lines.append("| %s | %s |" % (name, _fmt(metrics[name])))
    return "\n".join(lines)


def render_table_md(rows: Sequence[Dict[str, Any]], columns: Sequence[str],
                    width: int = 0) -> str:
    lines = ["| " + " | ".join(columns) + " |",
             "|" + "|".join(["---"] * len(columns)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(_fmt(row.get(c)) for c in columns) + " |")
    return "\n".join(lines)
