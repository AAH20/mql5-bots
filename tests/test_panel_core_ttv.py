"""
TDD contract for WAVE_TTV unit R2 — the first-run guidance line on Panel_Core.

WHAT THIS SUITE GOVERNS
-----------------------
Panel_Core is the shared SHELL of the fleet's on-chart panel and the panel a buyer meets
FIRST. Its four sibling panels each render a first-run line ON THE CHART that tells the
reader what they are looking at and that it is read-only:

  * Panel_Enforcement draws the row   "read-only: no order path; it displays a record"
  * Panel_Journal's subtitle ends      "-- read-only, <symbol> <period>"
  * Panel_News and Panel_Risk state their read-only boundary in the panel text they carry.

Panel_Core drew no such line. A buyer's first screen was a frame with a title, tab buttons
and a bare "chart=... tabs=..." status line — nothing that said what it is or that it places
no trades. This suite is the contract for the line that closes that gap.

It reads the panel's SOURCE TEXT only: no compiler is driven and nothing here claims a
compile or a Strategy Tester pass. What it proves is that the panel renders a guidance LABEL
whose text states what it is and that it is read-only / places no trades. A mirror case
mutates a copy and proves the predicate has teeth.

Run: pytest tests/test_panel_core_ttv.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import os
import re
from typing import List, Optional

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(REPO_ROOT, "mql5", "Panel_Core.mq5")

# The label factory the panel uses to draw on-chart text. A guidance LINE must reach the
# chart through a call to it, never sit in a comment or a log print. The pattern matches a
# CALL (`...);`) and not the function DEFINITION (whose parameter list is followed by `{`).
_LABEL_CALL = re.compile(r"PanelLabel\s*\(([^;]*?)\)\s*;", re.S)

# A read-only statement must say "read-only" AND name the boundary. Any of these forms is
# the boundary named; the sibling panels use "no order path" / "places no orders".
_BOUNDARY_PHRASES = ("no order path", "places no trades", "places no orders", "no trades")


def _read() -> str:
    with open(SOURCE, "r", encoding="utf-8") as fh:
        return fh.read()


def rendered_label_literals(src: str) -> List[str]:
    """Every string literal passed as an argument to a label call in `src`.

    The guidance line is a chart object: it must be a literal argument of a label call, so a
    line that exists only as a comment or a print is invisible to this predicate.
    """
    literals: List[str] = []
    for args in _LABEL_CALL.findall(src):
        literals.extend(re.findall(r'"([^"]*)"', args))
    return literals


def guidance_lines(src: str) -> List[str]:
    """The on-chart label texts that state the read-only boundary, in source order."""
    return [t for t in rendered_label_literals(src)
            if "read-only" in t.lower() and any(p in t.lower() for p in _BOUNDARY_PHRASES)]


def _extract_body(src: str, name: str) -> Optional[str]:
    """Brace-matched body of the function DEFINITION `name`.

    The header is matched as a definition — a parameter list closed by `)` and followed by
    `{` — so a comment that merely NAMES the routine above the definition is never mistaken
    for it. A naive first-occurrence match would return the comment's tail as the body.
    """
    m = re.search(r"\b%s\s*\([^;{}]*\)\s*\{" % re.escape(name), src)
    if m is None:
        return None
    open_brace = src.find("{", m.start())
    if open_brace < 0:
        return None
    depth = 0
    for i in range(open_brace, len(src)):
        ch = src[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return src[open_brace + 1:i]
    return None


# ------------------------------------------------------------------ the file exists


def test_panel_core_source_exists():
    assert os.path.isfile(SOURCE), "expected the panel source at %s" % SOURCE


# ------------------------------------------------------------------ the guidance line


def test_panel_core_renders_a_first_run_read_only_guidance_line():
    lines = guidance_lines(_read())
    assert lines, (
        "Panel_Core must render a first-run on-chart line stating it is read-only; "
        "no label literal combined 'read-only' with a boundary phrase")


def test_the_guidance_line_says_what_the_panel_is():
    lines = guidance_lines(_read())
    assert lines, "precondition: Panel_Core carries a read-only guidance line"
    assert "panel" in lines[0].lower(), (
        "the guidance line must say what the reader is looking at; got %r" % lines[0])


def test_the_guidance_line_is_drawn_on_the_chart_not_hidden_in_a_comment():
    src = _read()
    # The predicate only sees literals inside label calls, so a match proves it is drawn.
    assert guidance_lines(src), "the guidance line must be a rendered label"
    body = _extract_body(src, "PanelBuild")
    assert body is not None, "the panel build routine must exist"
    assert any("read-only" in t.lower() for t in re.findall(r'"([^"]*)"', body)), (
        "the guidance line must be drawn by the panel's build routine, "
        "so every first run shows it")


def test_the_guidance_predicate_is_not_vacuous(tmp_path):
    """Mirror case: strip the label calls from a copy and the predicate must find nothing."""
    src = _read()
    assert guidance_lines(src), "precondition: the live source carries the guidance line"
    stripped = _LABEL_CALL.sub("", src)          # remove every label call
    assert stripped != src, "the mutation did not apply"
    assert guidance_lines(stripped) == [], (
        "the predicate must not report a guidance line once the label calls are gone")


def test_the_guidance_line_adds_no_order_path():
    """The line is a read-only claim; the panel must still carry no order path in code."""
    src = _read()
    live = re.sub(r'"[^"]*"', '""', src)          # blank string-literal contents, keep offsets
    live = re.sub(r"//[^\n]*", "", live)          # blank line comments
    for token in ("OrderSend", "OrderSendAsync", "CTrade", "PositionOpen"):
        assert token not in live, (
            "Panel_Core must stay read-only: found an order-path token %r in code" % token)
