"""
Source-level contract for the System A panel:

  * ``mql5/panel/RiskGovernancePanel.mq5`` — the per-position risk read-out panel;
  * ``docs/SYSTEM_A_PANEL.md``             — its evidence-boundary documentation.

WHAT THIS SUITE CAN AND CANNOT PROVE. MetaEditor is NOT driven by this suite: no ``.mq5`` is
compiled or run here, and no live or demo account is traded. What CAN be proven without a
toolchain is the panel's STRUCTURE, read straight out of its source, plus the shared
compiler-free static linter's verdict (``harness.mq5_lint.lint_mq5``). Nothing here claims a
compile or a Strategy Tester pass.

THE PRODUCT. Per open position the panel must show entry, stop, take-profit, the money at the
stop and take-profit levels, and — the item that is the whole point — the live UNREALISED
result, named as a LOSS when it is one. The marketplace's top-listed experts show no drawdown,
no stop and no balance; this panel's job is to show the honest losing state.

A value the panel cannot compute renders the literal token ``NOT MEASURED`` — never a
fabricated ``0.0`` a reader would take for a measurement.

The checkers are pure functions over source text, so the failure paths the task cares about (a
missing row, a renderer with no loss branch, a missing invariant marker) are exercised on
synthetic fixtures rather than only on the live tree.

Run: pytest tests/test_system_a_panel.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import os
import re
from typing import List, Optional

from harness.mq5_lint import lint_mq5

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PANEL = os.path.join(REPO_ROOT, "mql5", "panel", "RiskGovernancePanel.mq5")
DOC = os.path.join(REPO_ROOT, "docs", "SYSTEM_A_PANEL.md")

HANDLERS = ("OnInit", "OnDeinit", "OnChartEvent", "OnTick")
EVENT_HANDLERS = ("OnInit", "OnDeinit", "OnChartEvent", "OnTick")

# The per-position rows the panel must render. The last one is the product.
REQUIRED_ROWS = (
    "entry",
    "stop",
    "take-profit",
    "money at stop",
    "money at take-profit",
    "unrealised",
)

REQUIRED_INVARIANTS = (
    "risk-limits-inputs",
    "no-martingale",
    "risk-gate",
    "stop-always",
    "no-fabricated-metrics",
    "deinit-cleanup",
    "provenance",
)

NOT_MEASURED = "NOT MEASURED"
LOSS_MARKER = "LOSS"


def _read(path: str) -> str:
    assert os.path.isfile(path), "expected the artifact at %s" % path
    with open(path, "r", encoding="utf-8") as fh:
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


# ------------------------------------------------------------------ pure predicates


def missing_rows(src: str) -> List[str]:
    """Per-position row labels absent from the source (empty == every row is rendered)."""
    return [row for row in REQUIRED_ROWS if row not in src]


def missing_invariants(src: str) -> List[str]:
    """Invariant markers the source does not declare."""
    return [inv for inv in REQUIRED_INVARIANTS if ("INVARIANT: %s" % inv) not in src]


def has_live_loss_branch(src: str) -> bool:
    """True when the unrealised renderer names a negative value as a LOSS."""
    body = _extract_body(src, "UnrealisedCell")
    if body is None:
        return False
    return LOSS_MARKER in body and re.search(r"<\s*0\.0", body) is not None


# ------------------------------------------------------------------ synthetic fixtures (RED paths)


GOOD_PANEL = (
    "#property strict\n"
    + "".join("// INVARIANT: %s\n" % inv for inv in REQUIRED_INVARIANTS)
    + "// BOOK-REF: mql5 p1178 6.4.7 OrderCalcMargin\n"
    + "string UnrealisedCell(const bool measurable, const double value)\n"
    + "  {\n"
    + "   if(!measurable)\n"
    + '      return "NOT MEASURED";\n'
    + "   if(value < 0.0)\n"
    + '      return "LOSS " + DoubleToString(value, 2);\n'
    + "   return DoubleToString(value, 2);\n"
    + "  }\n"
    + "// entry stop take-profit money at stop money at take-profit unrealised\n"
)

# The renderer never names a loss: a negative value would read as an ordinary number.
BAD_PANEL_NO_LOSS = GOOD_PANEL.replace(
    '   if(value < 0.0)\n      return "LOSS " + DoubleToString(value, 2);\n', ""
)

# A required row is gone (here the take-profit label).
BAD_PANEL_MISSING_ROW = GOOD_PANEL.replace("take-profit", "target")

# One invariant marker is gone.
BAD_PANEL_MISSING_INVARIANT = GOOD_PANEL.replace("// INVARIANT: stop-always\n", "")


def test_pure_row_predicate_has_teeth():
    assert missing_rows(GOOD_PANEL) == []
    missing = missing_rows(BAD_PANEL_MISSING_ROW)
    assert "take-profit" in missing, "a panel without the take-profit row must be flagged: %r" % missing


def test_pure_loss_predicate_has_teeth():
    assert has_live_loss_branch(GOOD_PANEL) is True
    assert has_live_loss_branch(BAD_PANEL_NO_LOSS) is False, (
        "a renderer with no loss branch must NOT satisfy the loss predicate")


def test_pure_invariant_predicate_has_teeth():
    assert missing_invariants(GOOD_PANEL) == []
    assert missing_invariants(BAD_PANEL_MISSING_INVARIANT) == ["stop-always"]


# ------------------------------------------------------------------ the file exists


def test_panel_source_exists():
    assert os.path.isfile(PANEL), "expected the panel source at %s" % PANEL


def test_doc_exists():
    assert os.path.isfile(DOC), "expected the evidence-boundary doc at %s" % DOC


# ------------------------------------------------------------------ handlers & shape


def test_panel_declares_the_required_handlers():
    src = _read(PANEL)
    for handler in HANDLERS:
        assert _declares(src, handler), "RiskGovernancePanel.mq5 declares no %s" % handler


def test_oninit_returns_int_as_the_fleet_gate_requires():
    # tools/check_mql5.py and harness/parity.py look for the literal `int OnInit(`.
    assert "int OnInit(" in _read(PANEL), "OnInit must be declared as `int OnInit(`"


def test_panel_declares_at_least_one_property():
    assert re.search(r"(?m)^\s*#property\b", _read(PANEL)), "no #property directive"


# ------------------------------------------------------------------ ChartID() prefix


def test_object_prefix_is_derived_from_chart_id():
    src = _read(PANEL)
    assert "ChartID()" in src, "the object prefix must be derived from ChartID()"
    assert re.search(r"g_prefix\s*=\s*PanelPrefix\s*\(", src), (
        "the prefix must be assigned from the ChartID()-derived helper")
    oninit = _extract_body(src, "OnInit")
    assert oninit is not None and re.search(r"g_prefix\s*=\s*PanelPrefix\s*\(", oninit), (
        "OnInit must set g_prefix before creating objects")


# ------------------------------------------------------------------ teardown


def test_ondeinit_deletes_every_object_it_created():
    src = _read(PANEL)
    ondeinit = _extract_body(src, "OnDeinit")
    assert ondeinit is not None, "OnDeinit body not found"
    assert "DeletePanelObjects" in ondeinit, "OnDeinit must run the object-teardown routine"
    teardown = _extract_body(src, "DeletePanelObjects")
    assert teardown is not None, "DeletePanelObjects routine not found"
    assert ("ObjectDelete(" in teardown or "ObjectsDeleteAll(" in teardown), (
        "teardown must actually delete objects")
    assert "g_prefix" in teardown, "teardown must delete by the ChartID()-derived prefix"


def test_timer_subscription_is_symmetric():
    src = _read(PANEL)
    assert "EventSetTimer(" in src, "expected a timer subscription"
    assert "EventKillTimer(" in src, "a timer subscription must have a matching release"
    ondeinit = _extract_body(src, "OnDeinit")
    assert ondeinit is not None and "EventKillTimer(" in ondeinit, (
        "the timer must be released in OnDeinit")


# ------------------------------------------------------------------ no blocking Sleep


def test_no_event_handler_calls_sleep():
    src = _read(PANEL)
    for handler in EVENT_HANDLERS:
        body = _extract_body(src, handler)
        assert body is not None, "%s body not found" % handler
        assert "Sleep(" not in body, "%s blocks the chart with Sleep(" % handler


# ------------------------------------------------------------------ the per-position rows (the product)


def test_renders_the_required_position_rows():
    src = _read(PANEL)
    missing = missing_rows(src)
    assert missing == [], "the panel must render every per-position row; missing %r" % missing


def test_uncomputable_values_render_the_literal_not_measured():
    src = _read(PANEL)
    assert NOT_MEASURED in src, "the NOT MEASURED token must appear in the source"
    cell = _extract_body(src, "LevelCell")
    assert cell is not None, "the level renderer not found"
    assert '"NOT MEASURED"' in cell, "the renderer must return the literal 'NOT MEASURED'"
    assert "DoubleToString" in cell, "a measurable value must be formatted, not zeroed"


def test_the_live_unrealised_value_comes_from_the_terminal():
    src = _read(PANEL)
    assert "POSITION_PROFIT" in src, (
        "the live unrealised P/L must come from the terminal's own POSITION_PROFIT")


def test_the_live_loss_branch_marks_a_negative_value_as_a_loss():
    assert has_live_loss_branch(_read(PANEL)) is True, (
        "the unrealised renderer must name a negative value as a LOSS")


def test_money_at_a_level_uses_tick_value_and_tick_size():
    src = _read(PANEL)
    assert "SYMBOL_TRADE_TICK_VALUE" in src, "money at a level needs the tick value"
    assert "SYMBOL_TRADE_TICK_SIZE" in src, "money at a level needs the tick size"


def test_stop_and_take_levels_read_from_the_position():
    src = _read(PANEL)
    assert "POSITION_SL" in src, "the stop level must be read from the position"
    assert "POSITION_TP" in src, "the take-profit level must be read from the position"


# ------------------------------------------------------------------ invariants & the linter gate


def test_carries_every_required_invariant_marker():
    missing = missing_invariants(_read(PANEL))
    assert missing == [], "missing INVARIANT marker(s): %r" % missing


def test_carries_a_book_ref_provenance_line():
    src = _read(PANEL)
    assert "BOOK-REF:" in src, "a BOOK-REF provenance line is mandatory"


def test_lint_mq5_returns_zero_problems():
    problems = lint_mq5(PANEL)
    assert problems == [], "mq5_lint reported problems:\n" + "\n".join(problems)


def test_lint_is_not_vacuous_on_a_deliberately_broken_copy(tmp_path):
    """The gate the previous test relies on must have teeth.

    The panel is clean, so a mutation must make the SAME linter complain — here a hardcoded
    lot constant (rule 5), which the panel deliberately never contains.
    """
    broken = tmp_path / "RiskGovernancePanel.mq5"
    mutated = _read(PANEL).replace("return INIT_SUCCEEDED;",
                                   "double maxLot = 5.0;\n   return INIT_SUCCEEDED;", 1)
    assert mutated != _read(PANEL), "the mutation did not apply"
    broken.write_text(mutated, encoding="utf-8")
    problems = lint_mq5(str(broken))
    assert problems != [], "the linter failed to flag a hardcoded lot constant"


# ------------------------------------------------------------------ the evidence boundary doc


def test_doc_declares_the_evidence_boundary():
    src = _read(DOC)
    assert "evidence boundary" in src.lower(), (
        "the doc must carry an explicit evidence-boundary section")
    assert re.search(r"MT5|MetaTrader|MetaEditor", src), (
        "the boundary must name the MT5 build / toolchain it is stated against")
    assert re.search(r"build", src, re.I), "the boundary must address the MT5 build"


def test_doc_states_no_live_account_was_traded():
    src = _read(DOC).lower()
    assert ("no live account" in src) or ("not traded" in src) or ("never traded" in src), (
        "the boundary must state that no live account was traded")


def test_doc_makes_no_performance_claim():
    src = _read(DOC).lower()
    for phrase in ("outperforms", "institutional-grade", "faster than",
                   "sub-millisecond", "zero-latency"):
        assert phrase not in src, "the doc must not assert %r as a measured fact" % phrase
