"""
TDD contract for WAVE_LAUNCH unit P2 -- ``Panel_Risk`` as a PRODUCT.

WRITTEN BEFORE THE DEEPENING, AND RUN AGAINST THE OLD PANEL FIRST. The old source renders four
rows (Risk amount / Position size / Exposure / Margin estimate) and nothing else, so on its first
run this suite failed as ASSERTIONS: ``missing_product_rows()`` returned both new rows, and
``has_live_loss_branch()`` found no loss renderer at all. No import error and no collection
error -- the subject is source text, so every checker here is a pure predicate and its RED path
is exercised on a synthetic fixture rather than only on the live tree.

WHAT THE PRODUCT IS

  * ``mql5/Panel_Risk.mq5`` -- a READ-ONLY on-chart risk read-out carrying six rows: the four it
    already had, plus **Money at stop** (the currency result if every open position's stop is
    hit) and the **live Unrealised P/L**, named ``LOSS`` when it is one. The unrealised row is
    the product: the category's top-listed experts show no drawdown and no losing state, and
    this panel renders the honest losing one instead of hiding it.
  * ``docs/PRODUCT_PANEL_RISK.md`` -- the evidence boundary, in the house style.

THE TWO RULES THE SUITE EXISTS TO HOLD

  1. A row the panel CANNOT compute renders the literal token ``NOT MEASURED``; a genuinely
     measured zero stays ``0.00``. The two must stay distinguishable, so a value that could not
     be computed is never a fabricated ``0.00``.
  2. The panel is READ-ONLY on the account: it has no order path, and none may be added.

What is NOT claimed anywhere in this file: that the panel was attached to a chart, that a live
or demo account was traded, or that any build string exists on this host.

Run: pytest tests/test_panel_risk_product.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import os
import re
from typing import List, Optional, Sequence, Tuple

import pytest

from harness import claim_audit as ca
from harness import parity
from harness.mq5_lint import lint_mq5
from mql5bots.panel.render import render_panel

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PANEL = os.path.join(REPO_ROOT, "mql5", "Panel_Risk.mq5")
DOC = os.path.join(REPO_ROOT, "docs", "PRODUCT_PANEL_RISK.md")

NOT_MEASURED = "NOT MEASURED"
LOSS_MARKER = "LOSS"

# The two rows this unit adds. Lower-case tokens so a case change is not a false failure.
PRODUCT_ROWS = ("money at stop", "unrealised")
# The four rows the panel already carried, kept as a regression floor.
KEPT_ROWS = ("risk amount", "position size", "exposure", "margin estimate")

# An order path, in any of its forms. The panel must contain none of these.
ORDER_PATH = ("OrderSend", "PositionOpen", "TRADE_ACTION_DEAL", "CTrade", "trade.Buy", "trade.Sell")

# Vocabulary the wave brief forbids outright for any bot or product.
FORBIDDEN_CLAIM_WORDS = (
    "profitable",
    "winner",
    "outperforms",
    "institutional-grade",
    "ai-driven",
    "latency",
)

# The six rows as the shared fixed-width renderer is driven. (label, state key)
RENDER_ROWS = (
    ("Risk amount", "risk_amount"),
    ("Position size", "position_size"),
    ("Exposure", "exposure"),
    ("Margin estimate", "margin"),
    ("Money at stop", "money_at_stop"),
    ("Unrealised", "unrealised"),
)


# ------------------------------------------------------------------ helpers


def _read(path: str) -> str:
    assert os.path.isfile(path), "expected the artifact at %s" % path
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def _extract_body(src: str, name: str) -> Optional[str]:
    """Brace-matched body of the function `name` (naive counting; adequate for these helpers)."""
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


def _render_state(**overrides):
    state = {
        "title": "RISK PANEL",
        "risk_amount": 100.0,
        "position_size": 10.0,
        "exposure": 110000.0,
        "margin": 1100.0,
        "money_at_stop": -100.0,
        "unrealised": -123.45,
    }
    state.update(overrides)
    return state


# ------------------------------------------------------------------ pure predicates


def missing_product_rows(src: str) -> List[str]:
    """Product row tokens absent from the source (empty == both are rendered)."""
    low = src.lower()
    return [row for row in PRODUCT_ROWS if row not in low]


def missing_kept_rows(src: str) -> List[str]:
    """Rows the panel must KEEP rendering, absent from the source."""
    low = src.lower()
    return [row for row in KEPT_ROWS if row not in low]


def order_path_hits(src: str) -> List[str]:
    """Order-path tokens present in the source (empty == read-only)."""
    return [token for token in ORDER_PATH if token in src]


def has_live_loss_branch(src: str) -> bool:
    """True when a renderer names a negative value as a LOSS rather than a bare number."""
    body = _extract_body(src, "LossCell")
    if body is None:
        return False
    return LOSS_MARKER in body and re.search(r"<\s*0\.0", body) is not None


def has_not_measured_branch(src: str, function: str) -> bool:
    """True when `function` renders the literal NOT MEASURED on its uncomputable branch."""
    body = _extract_body(src, function)
    if body is None:
        return False
    return ('"%s"' % NOT_MEASURED) in body and re.search(r"if\s*\(\s*!\s*measurable\s*\)", body) is not None


# A line that FORBIDS the vocabulary (or quotes it in backticks) names the words rather than
# asserting them -- the same exemption the repo's own grounding guard applies.
_PROHIBITION = re.compile(r"(never|\bno\b|\bnot\b|\bban\w*|do not|don't|forbid\w*)", re.I)


def claim_word_hits(text: str, words: Sequence[str]) -> List[Tuple[str, str]]:
    """(word, line) for each forbidden word ASSERTED on a line that does not forbid it."""
    hits: List[Tuple[str, str]] = []
    for line in text.splitlines():
        if _PROHIBITION.search(line) or "`" in line:
            continue
        low = line.lower()
        for word in words:
            if word in low:
                hits.append((word, line.strip()))
    return hits


# ------------------------------------------------------------------ synthetic fixtures (RED paths)


GOOD_PANEL = (
    "#property strict\n"
    "string LossCell(const bool measurable, const double value)\n"
    "  {\n"
    "   if(!measurable)\n"
    '      return "NOT MEASURED";\n'
    "   if(value < 0.0)\n"
    '      return "LOSS " + DoubleToString(value, 2);\n'
    "   return DoubleToString(value, 2);\n"
    "  }\n"
    "// money at stop unrealised\n"
)

# The renderer never names a loss: a negative value would read as an ordinary number.
BAD_PANEL_NO_LOSS = GOOD_PANEL.replace(
    '   if(value < 0.0)\n      return "LOSS " + DoubleToString(value, 2);\n', ""
)
# A product row is gone (here the live unrealised row).
BAD_PANEL_MISSING_ROW = GOOD_PANEL.replace("unrealised", "equity")
# An order path has appeared: the panel is no longer read-only.
BAD_PANEL_ORDERS = GOOD_PANEL + "void OnTick() { OrderSend(req, res); }\n"


def test_pure_row_predicate_has_teeth():
    assert missing_product_rows(GOOD_PANEL) == []
    missing = missing_product_rows(BAD_PANEL_MISSING_ROW)
    assert "unrealised" in missing, "a panel without the unrealised row must be flagged: %r" % missing


def test_pure_loss_predicate_has_teeth():
    assert has_live_loss_branch(GOOD_PANEL) is True
    assert has_live_loss_branch(BAD_PANEL_NO_LOSS) is False, (
        "a renderer with no loss branch must NOT satisfy the loss predicate")


def test_pure_not_measured_predicate_has_teeth():
    assert has_not_measured_branch(GOOD_PANEL, "LossCell") is True
    stripped = GOOD_PANEL.replace('   if(!measurable)\n      return "NOT MEASURED";\n', "")
    assert has_not_measured_branch(stripped, "LossCell") is False, (
        "a renderer with no NOT MEASURED branch must NOT satisfy the predicate")


def test_pure_order_path_predicate_has_teeth():
    assert order_path_hits(GOOD_PANEL) == []
    assert order_path_hits(BAD_PANEL_ORDERS) == ["OrderSend"], (
        "an order path in the source must be flagged, not tolerated")


# ------------------------------------------------------------------ the artifacts exist


def test_panel_source_exists():
    assert os.path.isfile(PANEL), "expected the panel source at %s" % PANEL


def test_product_doc_exists():
    assert os.path.isfile(DOC), "expected the product doc at %s" % DOC


# ------------------------------------------------------------------ the product rows


def test_panel_renders_the_two_product_rows():
    missing = missing_product_rows(_read(PANEL))
    assert missing == [], "the deepened panel must render both product rows; missing %r" % missing


def test_panel_keeps_the_four_rows_it_already_carried():
    missing = missing_kept_rows(_read(PANEL))
    assert missing == [], "deepening must not drop a row; missing %r" % missing


def test_money_at_stop_is_derived_from_the_positions_own_stop():
    body = _extract_body(_read(PANEL), "MoneyAtStop")
    assert body is not None, "MoneyAtStop() not found"
    assert "POSITION_SL" in body, (
        "money at the stop must come from the position's own stop level, not a made-up distance")
    assert "SYMBOL_TRADE_TICK_VALUE" in body and "SYMBOL_TRADE_TICK_SIZE" in body, (
        "money at a level needs the broker's tick value and tick size")
    assert "sum +=" in body, "the row is the SUM over the open positions"


def test_money_at_stop_is_all_or_nothing_not_a_partial_sum():
    """A leg without a stop must void the WHOLE row.

    Skipping the unstoppable leg (a `continue`) would report a partial sum as if it were the
    total -- a fabricated figure, which is the defect this panel exists to refuse.
    """
    body = _extract_body(_read(PANEL), "MoneyAtStop")
    assert body is not None, "MoneyAtStop() not found"
    assert "return false" in body, (
        "an unreadable or stop-less leg must void the row, not be skipped")
    assert "continue" not in body, (
        "MoneyAtStop() must not skip a leg: a partial sum presented as the total is a "
        "fabricated number")


def test_the_live_unrealised_row_comes_from_the_terminal():
    body = _extract_body(_read(PANEL), "UnrealisedTotal")
    assert body is not None, "UnrealisedTotal() not found"
    assert "POSITION_PROFIT" in body, (
        "the live unrealised P/L must come from the terminal's own POSITION_PROFIT")
    assert "POSITION_SWAP" in body, "the live figure carries the position's swap"
    assert "sum +=" in body, "the row is the SUM over the open positions"


def test_a_negative_unrealised_value_is_named_a_loss():
    assert has_live_loss_branch(_read(PANEL)) is True, (
        "the renderer must name a negative value as a LOSS, not leave a bare negative number")


def test_uncomputable_rows_render_the_literal_not_measured():
    src = _read(PANEL)
    assert NOT_MEASURED in src, "the NOT MEASURED token must appear in the source"
    for function in ("LossCell", "RiskCell"):
        assert has_not_measured_branch(src, function), (
            "%s must return the literal 'NOT MEASURED' on its uncomputable branch" % function)
    assert "DoubleToString" in src, "a measurable value must be formatted, not zeroed"


def test_both_product_rows_are_rendered_through_the_loss_renderer():
    """The two money rows share one renderer, so neither can quietly drop the LOSS naming."""
    body = _extract_body(_read(PANEL), "RenderPanel")
    assert body is not None, "RenderPanel() not found"
    assert body.count("LossCell(") >= 2, (
        "both money rows must go through LossCell(); found %d call(s)" % body.count("LossCell("))


# ------------------------------------------------------------------ read-only on the account


def test_panel_has_no_order_path():
    hits = order_path_hits(_read(PANEL))
    assert hits == [], "the panel is READ-ONLY on the account; found an order path: %r" % hits


def test_panel_states_that_it_is_read_only():
    low = _read(PANEL).lower()
    assert "read-only" in low, "the source must state its read-only boundary in words"


# ------------------------------------------------------------------ the shared static gates


def test_panel_carries_every_mandatory_invariant_and_book_ref():
    problems = parity.check_ea(PANEL)
    assert problems == [], "parity gate reported:\n" + "\n".join(problems)


def test_lint_mq5_returns_zero_problems():
    problems = lint_mq5(PANEL)
    assert problems == [], "mq5_lint reported problems:\n" + "\n".join(problems)


def test_lint_is_not_vacuous_on_a_deliberately_broken_copy(tmp_path):
    """The gate the previous test relies on must have teeth."""
    broken = tmp_path / "Panel_Risk.mq5"
    mutated = _read(PANEL).replace("return INIT_SUCCEEDED;",
                                   "double maxLot = 5.0;\n   return INIT_SUCCEEDED;", 1)
    assert mutated != _read(PANEL), "the mutation did not apply"
    broken.write_text(mutated, encoding="utf-8")
    problems = lint_mq5(str(broken))
    assert problems != [], "the linter failed to flag a hardcoded lot constant"


# ------------------------------------------------------------------ the shared renderer


def test_renderer_shows_the_two_product_rows_with_a_live_loss():
    lines = render_panel(_render_state(), RENDER_ROWS, 34)
    text = "\n".join(lines)
    assert "Money at stop" in text, text
    assert "Unrealised" in text, text
    assert "-123.45" in text, "the live loss must be shown as a NEGATIVE NUMBER:\n" + text
    for line in lines:
        assert len(line) == 34, "every line must be exactly the panel width: %r" % line


def test_renderer_marks_an_uncomputable_row_not_measured():
    state = _render_state(money_at_stop=None, unrealised=None)
    text = "\n".join(render_panel(state, RENDER_ROWS, 34))
    assert text.count(NOT_MEASURED) == 2, text
    assert "-123.45" not in text, "a value that was not measured must not render as a number"


def test_renderer_keeps_a_measured_zero_distinguishable_from_not_measured():
    text = "\n".join(render_panel(_render_state(unrealised=0.0), RENDER_ROWS, 34))
    assert "0.00" in text, "a genuinely measured zero stays 0.00:\n" + text
    assert NOT_MEASURED not in text, "a measured zero is not the NOT MEASURED token:\n" + text


# ------------------------------------------------------------------ the documented formula


def money_at_level(entry, level, lots, is_buy, tick_value, tick_size):
    """A MIRROR of the formula documented for the MQL5 row -- not a test of the MQL5 run.

    The panel's arithmetic is not exercised on this host (no chart attach, no Strategy Tester
    pass). This mirror checks that the formula the DOCUMENT states is arithmetically right, so a
    wrong formula cannot be published as the product's specification.
    """
    direction = 1.0 if is_buy else -1.0
    return direction * ((level - entry) / tick_size) * tick_value * lots


def test_the_documented_money_at_stop_formula_is_arithmetically_right():
    # A long 1.00 lot, entry 1.10000, stop 1.09000, tick 0.00001 = $1.00: 1000 ticks * -$1
    assert money_at_level(1.10000, 1.09000, 1.0, True, 1.0, 0.00001) == pytest.approx(-1000.0)
    # The same stop on a SHORT is above the entry, and is still a loss.
    assert money_at_level(1.10000, 1.11000, 1.0, False, 1.0, 0.00001) == pytest.approx(-1000.0)
    # A stop on the gaining side of a trailing position is not a loss.
    assert money_at_level(1.10000, 1.11000, 1.0, True, 1.0, 0.00001) == pytest.approx(1000.0)
    # Half the size, half the money.
    assert money_at_level(1.10000, 1.09000, 0.5, True, 1.0, 0.00001) == pytest.approx(-500.0)


# ------------------------------------------------------------------ the product doc


def _doc() -> str:
    return _read(DOC)


def test_doc_declares_the_evidence_boundary():
    low = _doc().lower()
    assert "evidence boundary" in low, "the doc must carry an explicit evidence-boundary section"
    assert "not exercised" in low or "stub" in low, (
        "the boundary must name what is a stub / not exercised")
    assert "not measured" in low, "the boundary must be able to say NOT MEASURED"


def test_doc_states_the_panel_is_read_only_with_no_order_path():
    low = _doc().lower()
    assert "read-only" in low, "the doc must state the read-only boundary"
    assert "no order path" in low, "the doc must state outright that the panel has no order path"


def test_doc_states_the_mt5_build_as_not_measured():
    low = _doc().lower()
    assert "mt5 build" in low, "the boundary must address the MT5 build"
    assert "not measured" in low, (
        "no build string exists on this host, so the build must be stated as NOT MEASURED")


def test_doc_states_the_not_measured_token_rule():
    low = _doc().lower()
    assert "not measured" in low, "the doc must state the token contract"
    assert "never a fabricated" in low or "never a fabricated `0.00`" in low, (
        "the doc must state that an uncomputable row is never a fabricated 0.00")


def test_doc_cites_the_measured_comparator_figures():
    text = _doc()
    assert "$99" in text and "686" in text, (
        "the category comparator (Forex Trade Manager, $99 / 686 rev) must be cited")
    assert "$100" in text and "216" in text, (
        "the feature-comparable comparator (Trade Assistant, $100 / 216 rev) must be cited")


def test_doc_makes_no_performance_claim():
    problems = ca.audit_file(DOC)
    assert problems == [], problems
    hits = claim_word_hits(_doc(), FORBIDDEN_CLAIM_WORDS)
    assert hits == [], "the doc asserts forbidden claim word(s): %r" % hits


def test_the_claim_word_predicate_has_teeth():
    assert claim_word_hits("The panel is profitable.\n", FORBIDDEN_CLAIM_WORDS) == [
        ("profitable", "The panel is profitable.")]
    assert claim_word_hits("Never write `profitable` as a fact.\n", FORBIDDEN_CLAIM_WORDS) == []
    assert claim_word_hits("Do not call it profitable.\n", FORBIDDEN_CLAIM_WORDS) == []


def test_doc_declares_what_this_unit_did_not_do():
    low = _doc().lower()
    assert "no live account" in low or "not traded" in low or "never traded" in low, (
        "the boundary must state that no live account was traded")


def test_doc_and_panel_agree_about_the_row_set():
    """The doc's row list and the panel's row list must not drift apart."""
    low = _doc().lower()
    for row in PRODUCT_ROWS:
        assert row in low, "the doc must name the %r row it documents" % row
