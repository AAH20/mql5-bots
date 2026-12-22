"""
Source-level contract for mql5/Panel_Risk.mq5 — the read-only risk panel.

MetaEditor is absent from the fleet's normal path, so this panel cannot be compiled or run
here, and NOTHING in this file claims a compile or a Strategy Tester pass. What CAN be proven
without a toolchain is the panel's STRUCTURE, read straight out of its source, plus the shared
static linter's verdict. So this suite asserts, over the source TEXT only:

  * the panel declares the handlers a chart panel must carry — OnInit, OnDeinit and
    OnChartEvent — plus OnTick, which the fleet-wide static gate (tools/check_mql5.py and
    harness/parity.py) also requires of every non-template .mq5;
  * its chart objects are namespaced by a ChartID()-derived prefix, so two charts never
    collide and teardown can delete exactly what this instance created;
  * OnDeinit tears down every object it created and kills the timer it set (symmetric
    EventSetTimer <-> EventKillTimer);
  * no event handler blocks the chart with Sleep(;
  * the four risk rows exist, and the uncomputable case renders the literal 'NOT MEASURED'
    rather than a fabricated 0;
  * the margin row is computed with OrderCalcMargin (MQL5 Programming for Traders §6.4.7,
    p1178), and the panel cites both book anchors (§6.4.7 p1178, §7.1.10 p1616);
  * harness.mq5_lint.lint_mq5 returns ZERO problems for the file.

Run: pytest tests/test_panel_risk_source.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import os
import re
from typing import Optional

from harness.mq5_lint import lint_mq5

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(REPO_ROOT, "mql5", "Panel_Risk.mq5")

HANDLERS = ("OnInit", "OnDeinit", "OnChartEvent", "OnTick")
EVENT_HANDLERS = ("OnInit", "OnDeinit", "OnChartEvent", "OnTick")

ROW_LABELS = ("Risk amount", "Position size", "Exposure", "Margin estimate")


def _read() -> str:
    with open(SOURCE, "r", encoding="utf-8") as fh:
        return fh.read()


def _declares(src: str, name: str) -> bool:
    return re.search(r"\b%s\s*\(" % re.escape(name), src) is not None


def _extract_body(src: str, name: str) -> Optional[str]:
    """Brace-matched body of the function `name` (naive counting; adequate for these handlers)."""
    m = re.search(r"\b%s\s*\(" % re.escape(name), src)
    if m is None:
        return None
    open_brace = src.find("{", m.end())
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


# --------------------------------------------------------------------- the file exists

def test_panel_source_exists():
    assert os.path.isfile(SOURCE), "expected the panel source at %s" % SOURCE


# --------------------------------------------------------------------- handlers

def test_panel_declares_the_required_handlers():
    src = _read()
    for handler in HANDLERS:
        assert _declares(src, handler), "Panel_Risk.mq5 declares no %s" % handler


def test_oninit_returns_int_as_the_fleet_gate_requires():
    # tools/check_mql5.py and harness/parity.py look for the literal `int OnInit(`.
    assert "int OnInit(" in _read(), "OnInit must be declared as `int OnInit(`"


def test_panel_declares_at_least_one_property():
    assert re.search(r"(?m)^\s*#property\b", _read()), "no #property directive"


# --------------------------------------------------------------------- ChartID() prefix

def test_object_prefix_is_derived_from_chart_id():
    src = _read()
    assert "ChartID()" in src, "the object prefix must be derived from ChartID()"
    assert re.search(r"g_prefix\s*=\s*PanelPrefix\s*\(", src), (
        "the prefix must be assigned from the ChartID()-derived helper")
    # The prefix is set during setup, before any object is created.
    oninit = _extract_body(src, "OnInit")
    assert oninit is not None and re.search(r"g_prefix\s*=\s*PanelPrefix\s*\(", oninit), (
        "OnInit must set g_prefix before creating objects")


# --------------------------------------------------------------------- teardown

def test_ondeinit_deletes_every_object_it_created():
    src = _read()
    ondeinit = _extract_body(src, "OnDeinit")
    assert ondeinit is not None, "OnDeinit body not found"
    assert "DeletePanelObjects" in ondeinit, (
        "OnDeinit must run the object-teardown routine")
    teardown = _extract_body(src, "DeletePanelObjects")
    assert teardown is not None, "DeletePanelObjects routine not found"
    assert ("ObjectDelete(" in teardown or "ObjectsDeleteAll(" in teardown), (
        "teardown must actually delete objects")
    assert "g_prefix" in teardown, "teardown must delete by the ChartID()-derived prefix"


def test_timer_subscription_is_symmetric():
    src = _read()
    assert "EventSetTimer(" in src, "expected a timer subscription"
    assert "EventKillTimer(" in src, "a timer subscription must have a matching release"
    ondeinit = _extract_body(src, "OnDeinit")
    assert ondeinit is not None and "EventKillTimer(" in ondeinit, (
        "the timer must be released in OnDeinit")


# --------------------------------------------------------------------- no blocking Sleep

def test_no_event_handler_calls_sleep():
    src = _read()
    for handler in EVENT_HANDLERS:
        body = _extract_body(src, handler)
        assert body is not None, "%s body not found" % handler
        assert "Sleep(" not in body, "%s blocks the chart with Sleep(" % handler


# --------------------------------------------------------------------- the risk row set

def test_renders_the_four_risk_rows():
    src = _read()
    for label in ROW_LABELS:
        assert label in src, "the panel must render the %r row" % label


def test_uncomputable_values_render_the_literal_not_measured():
    src = _read()
    assert "NOT MEASURED" in src, "the NOT MEASURED token must appear in the source"
    # It is returned as a literal, and the measured path is a real number — never a
    # zero stand-in for a value that could not be computed.
    cell = _extract_body(src, "RiskCell")
    assert cell is not None, "RiskCell renderer not found"
    assert '"NOT MEASURED"' in cell, "RiskCell must return the literal 'NOT MEASURED'"
    assert "DoubleToString" in cell, "a measurable value must be formatted, not zeroed"
    assert re.search(r"if\s*\(\s*!\s*measurable\s*\)", cell), (
        "the uncomputable branch must be the NOT MEASURED return")


# --------------------------------------------------------------------- OrderCalcMargin + book refs

def test_margin_uses_order_calc_margin():
    src = _read()
    assert "OrderCalcMargin(" in src, (
        "the margin figure must come from OrderCalcMargin (MQL5 6.4.7, p1178)")


def test_cites_the_required_book_anchors():
    src = _read()
    assert "BOOK-REF:" in src, "a BOOK-REF provenance line is mandatory"
    assert "6.4.7" in src and "p1178" in src, "must cite 6.4.7 OrderCalcMargin (p1178)"
    assert "7.1.10" in src and "p1616" in src, "must cite 7.1.10 (p1616)"


# --------------------------------------------------------------------- the shared linter gate

def test_lint_mq5_returns_zero_problems():
    """The compiler-free static gate must find nothing in this file."""
    problems = lint_mq5(SOURCE)
    assert problems == [], "mq5_lint reported problems:\n" + "\n".join(problems)


def test_lint_is_not_vacuous_on_a_deliberately_broken_copy(tmp_path):
    """Mirror case: the gate the previous test relies on must have teeth.

    The panel is clean, so a mutation must make the SAME linter complain — here a hardcoded
    lot constant (rule 5), which the panel deliberately never contains.
    """
    broken = tmp_path / "Panel_Risk.mq5"
    mutated = _read().replace("return INIT_SUCCEEDED;",
                              "double maxLot = 5.0;\n   return INIT_SUCCEEDED;", 1)
    assert mutated != _read(), "the mutation did not apply"
    broken.write_text(mutated, encoding="utf-8")
    problems = lint_mq5(str(broken))
    assert problems != [], "the linter failed to flag a hardcoded lot constant"
