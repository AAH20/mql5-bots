"""
System A — the OPERATOR CONSOLE: source-level contract for the console integration.

WHAT THIS SUITE GOVERNS
-----------------------
The four on-chart panels (``Panel_Core``, ``Panel_Journal``, ``Panel_News``, ``Panel_Risk``)
are the system's interface to a human. ``src/mql5bots/system/console.py`` integrates them: it
names them, states exactly what each one shows the operator, states exactly what the operator
CANNOT do, and asserts the read-only boundary over the source of all four panels and of the
console itself.

THE ONE RULE THIS SUITE EXISTS TO HOLD
--------------------------------------
The console is READ-ONLY on the account. Not one panel places an order, sizes a position on
the account, or holds a risk budget; the console is the system's interface to a human, NOT a
control surface. ``order_path_hits`` reads that boundary straight out of each source — a token
USED as code is an order path, a token merely NAMED (in a comment, or in the console's own
``ORDER_PATH`` list) is not — and synthetic fixtures prove the check has teeth both ways.

WHAT IS NOT CLAIMED HERE
------------------------
MetaEditor is not driven by this suite: no ``.mq5`` is compiled or run here, and no live or
demo account is traded. The panels' compiles are recorded in ``docs/SYSTEM_A_CONSOLE.md`` with
their ``Result:`` lines quoted; this suite proves structure, the read-only invariant, and the
console's presentation contract.

Run: pytest tests/test_system_a_console.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import os
import re
import sys
from typing import Dict, List, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(_HERE)
for _p in (ROOT, os.path.join(ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from harness import claim_audit as ca                       # noqa: E402
from mql5bots.panel import journal_view, risk_view          # noqa: E402
from mql5bots.system import console as C                    # noqa: E402

DOC = os.path.join(ROOT, "docs", "SYSTEM_A_CONSOLE.md")
CONSOLE_SRC = os.path.join(ROOT, "src", "mql5bots", "system", "console.py")

NOT_MEASURED = "NOT MEASURED"

# The four panels the console integrates, in the order the brief names them.
EXPECTED_PANELS = ("Panel_Core", "Panel_Journal", "Panel_News", "Panel_Risk")

# Tokens that must appear in each panel's SOURCE — proof that the console's declared
# "what the operator sees" is the panel's real read-out and not an invention. Each is a
# literal string the panel itself contains.
PANEL_PROOF_TOKENS: Dict[str, Tuple[str, ...]] = {
    "Panel_Core": ("bordered panel", "tab buttons", "status", "title", "mql5-bots panel"),
    "Panel_Journal": ("Performance", "Distribution", "Streaks and drawdown", "Timing"),
    "Panel_News": ("BLOCKED", "CLEAR", "blackout lifts in %d min",
                   "blackout events: %d", "blocked currencies: ", "NOT MEASURED"),
    "Panel_Risk": ("Risk amount", "Position size", "Exposure", "Margin estimate",
                   "Money at stop", "Unrealised P/L"),
}

# Vocabulary the wave brief forbids for any bot or product. Named here to check the doc does
# not assert them; a line that forbids or quotes them is exempt (see claim_word_hits).
FORBIDDEN_CLAIM_WORDS = ("outperforms", "institutional-grade", "faster than",
                         "sub-millisecond", "zero-latency", "ai-driven")


def _read(path: str) -> str:
    assert os.path.isfile(path), "expected the artifact at %s" % path
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def _doc() -> str:
    return _read(DOC)


def _panel_source(name: str) -> str:
    panel = next(p for p in C.PANELS if p.name == name)
    return _read(panel.path())


# ------------------------------------------------------------------ predicate teeth (RED paths)

# A line that FORBIDS the vocabulary (or quotes it in backticks) names the words rather than
# asserting them — the same exemption the repo's own grounding guard applies.
_PROHIBITION = re.compile(r"(never|\bno\b|\bnot\b|\bban\w*|do not|don't|forbid\w*)", re.I)


def claim_word_hits(text: str, words: Tuple[str, ...]) -> List[Tuple[str, str]]:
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


# A real order path: a call the terminal would execute.
FIXTURE_ORDER_CALL = "void OnTick()\n  {\n   OrderSend(req, res);\n  }\n"
# A token that is only NAMED — in a comment, and in a string. Neither is an order path.
FIXTURE_NAMED_COMMENT = "// every entry passes a gate before OrderSend\n"
FIXTURE_NAMED_STRING = 'PrintFormat("no OrderSend is ever called from a panel");\n'


def test_order_path_check_flags_a_real_call():
    assert C.order_path_hits(FIXTURE_ORDER_CALL) == ["OrderSend"], (
        "an order path used as code must be flagged, not tolerated")


def test_order_path_check_ignores_a_token_merely_named_in_a_comment():
    assert C.order_path_hits(FIXTURE_NAMED_COMMENT) == [], (
        "a token NAMED in a comment is not an order path")


def test_order_path_check_ignores_a_token_merely_named_in_a_string():
    assert C.order_path_hits(FIXTURE_NAMED_STRING) == [], (
        "a token NAMED in a string literal is not an order path")


def test_order_path_check_flags_a_ctrade_wrapper():
    assert C.order_path_hits("CTrade trade; trade.Buy(0.1, _Symbol);") == ["CTrade", "trade.Buy"], (
        "the CTrade wrapper is an order path and must be flagged")


# ------------------------------------------------------------------ the console module imports

def test_console_module_is_importable():
    assert C.PANEL_NAMES == EXPECTED_PANELS, (
        "the console must integrate exactly the four panels; got %r" % (C.PANEL_NAMES,))


def test_every_declared_panel_source_exists_and_is_substantial():
    for panel in C.PANELS:
        path = panel.path()
        assert os.path.isfile(path), "the console declares a panel with no source: %s" % path
        assert len(_read(path)) > 2000, "%s is suspiciously small" % panel.name


# ------------------------------------------------------------------ the read-only boundary

def test_no_panel_has_an_order_path():
    violations = C.panel_order_path_violations()
    assert violations == {}, (
        "a panel is not read-only; it reaches the account via %s" % violations)


def test_the_console_itself_has_no_order_path():
    assert C.console_order_path_violations() == [], (
        "the console must not carry an order path of its own")


def test_the_whole_console_is_read_only():
    assert C.console_is_read_only() is True
    assert C.read_only_violations() == {}, C.read_only_violations()


def test_the_read_only_check_is_not_vacuous(tmp_path):
    """Mirror case: a mutated panel that grows an order path must be flagged by the same check.

    The live panels are clean, so the check could pass by inspecting nothing. Here a real call
    is injected into a copy of Panel_Risk and the SAME predicate must complain.
    """
    broken = tmp_path / "Panel_Risk.mq5"
    broken.write_text(_panel_source("Panel_Risk") + "\nvoid OnTick(){ OrderSend(req, res); }\n",
                      encoding="utf-8")
    hits = C.order_path_hits(_read(str(broken)))
    assert hits == ["OrderSend"], "the read-only check failed to flag an injected order path"


def test_every_panel_states_its_read_only_boundary_in_words():
    # The shell states the boundary as "sizes and places no order"; the three tabs state it as
    # "read-only" / "no order path". Any of these forms is the boundary stated in words.
    forms = ("read-only", "no order path", "places no order", "places no orders")
    for panel in C.PANELS:
        low = _panel_source(panel.name).lower()
        assert any(form in low for form in forms), (
            "%s must state its read-only boundary in words" % panel.name)


def test_panel_risk_declares_the_read_only_invariant_marker():
    assert "INVARIANT: read-only-account" in _panel_source("Panel_Risk"), (
        "Panel_Risk must declare the read-only-account invariant over its source")


# ------------------------------------------------------------------ what the operator sees

def test_every_panel_declares_what_the_operator_sees():
    seen = C.what_the_operator_sees()
    assert set(seen) == set(EXPECTED_PANELS)
    for name, items in seen.items():
        assert items, "%s declares nothing the operator sees" % name


def test_the_declared_view_is_backed_by_the_panel_source():
    """The console's 'what the operator sees' must be the panel's real read-out, not an invention."""
    for name, tokens in PANEL_PROOF_TOKENS.items():
        src = _panel_source(name)
        for token in tokens:
            assert token in src, "%s does not contain the token %r the console declares" % (name, token)


def test_risk_panel_view_matches_the_risk_mirror_row_set():
    declared = tuple(item for item in C.RISK_ROWS)
    mirrored = tuple(label for label, _value, _unit in
                     risk_view.risk_rows(10000.0, 1.0, 10.0, [{"lots": 1.0, "entry": 1.1}]))
    assert declared[:4] == mirrored, (
        "the console's account rows must match the risk mirror: %r vs %r" % (declared[:4], mirrored))


def test_journal_panel_view_matches_the_journal_mirror_page_titles():
    declared = tuple(item for item in C.what_the_operator_sees()["Panel_Journal"])
    mirrored = tuple(title for title, _keys in journal_view.JOURNAL_PAGES)
    assert declared == mirrored, (
        "the console's journal pages must match the journal mirror: %r vs %r" % (declared, mirrored))


# ------------------------------------------------------------------ what the operator CANNOT do

def test_the_cannot_do_list_states_the_read_only_boundary():
    joined = " ".join(C.WHAT_THE_OPERATOR_CANNOT_DO).lower()
    assert "place an order" in joined, "the boundary must say the operator cannot place an order"
    assert "size a position on the account" in joined, (
        "the boundary must say nothing is sized on the account")
    assert "risk budget" in joined, "the boundary must say the panels hold no risk budget"
    assert "order path" in joined, "the boundary must say no panel has an order path"


def test_the_cannot_do_list_is_a_control_surface_disclaimer():
    joined = " ".join(C.WHAT_THE_OPERATOR_CANNOT_DO).lower()
    assert "control it" in joined or "not control" in joined, (
        "the boundary must state the console renders state rather than controlling it")


def test_the_cannot_do_list_names_the_news_veto_not_a_return():
    joined = " ".join(C.WHAT_THE_OPERATOR_CANNOT_DO).lower()
    assert "blocks around it" in joined, (
        "the boundary must state that the news panel BLOCKS around the event")


# ------------------------------------------------------------------ the shared loss renderer

def test_loss_cell_names_a_negative_a_loss():
    assert C.loss_cell(-123.45) == "LOSS -123.45", C.loss_cell(-123.45)


def test_loss_cell_renders_an_uncomputable_value_not_measured():
    assert C.loss_cell(None) == NOT_MEASURED


def test_loss_cell_keeps_a_measured_zero_distinguishable():
    assert C.loss_cell(0.0) == "0.00", "a genuinely measured zero must render 0.00"
    assert C.loss_cell(123.4) == "123.40"


# ------------------------------------------------------------------ the panel renderers

def test_risk_panel_renders_the_six_rows_and_names_the_live_loss():
    lines = C.render_risk_panel(10000.0, 1.0, 10.0, [{"lots": 1.0, "entry": 1.1}],
                                money_at_stop=-100.0, unrealised=-123.45, width=34)
    text = "\n".join(lines)
    for row in C.RISK_ROWS:
        assert row in text, "the risk panel must render %r:\n%s" % (row, text)
    assert "LOSS -123.45" in text, "the live loss must be named LOSS:\n" + text
    for line in lines:
        assert len(line) == 34, "every line must be exactly the panel width: %r" % line


def test_risk_panel_renders_uncomputable_money_rows_not_measured():
    lines = C.render_risk_panel(10000.0, 1.0, 10.0, None, width=34)
    text = "\n".join(lines)
    assert text.count(NOT_MEASURED) >= 2, text
    assert "LOSS" not in text, "nothing was measured, so nothing may be named a LOSS:\n" + text


def test_journal_panel_renders_not_measured_for_an_empty_book():
    text = C.render_journal_panel(journal_view.journal_stats_extended([]))
    assert NOT_MEASURED in text, "an empty book must render NOT MEASURED:\n" + text


def test_news_panel_renders_the_blocked_state():
    text = "\n".join(C.render_news_status(True, 12, 2, ["USD", "EUR"], width=40))
    assert "BLOCKED" in text
    assert "12 min" in text, "the blocked state must say when the blackout lifts:\n" + text
    assert "USD EUR" in text, "the blocked state must name the blocked currencies:\n" + text


def test_news_panel_renders_clear_and_not_measured():
    assert "CLEAR" in "\n".join(C.render_news_status(False, width=40))
    assert NOT_MEASURED in "\n".join(C.render_news_status(None, width=40))


# ------------------------------------------------------------------ the console view

def test_the_tab_strip_lists_the_four_panels_at_a_fixed_width():
    lines = C.render_tabs(64)
    text = "\n".join(lines)
    for name in EXPECTED_PANELS:
        assert name in text, "the tab strip must name %s" % name
    for line in lines:
        assert len(line) == 64, "every tab line must be exactly 64 chars: %r" % line


def test_the_console_view_states_what_is_seen_and_what_cannot_be_done():
    text = C.render_console(64)
    for name in EXPECTED_PANELS:
        assert name in text, "the console view must name %s" % name
    assert "What the operator sees:" in text
    assert "What the operator CANNOT do:" in text


def test_the_read_only_report_shows_every_panel_read_only():
    report = C.read_only_report()
    for name in EXPECTED_PANELS:
        assert name in report
    assert "READ-ONLY" in report, report


# ------------------------------------------------------------------ the doc

def test_doc_exists():
    assert os.path.isfile(DOC), "expected the console doc at %s" % DOC


def test_doc_declares_the_evidence_boundary():
    low = _doc().lower()
    assert "evidence boundary" in low, "the doc must carry an explicit evidence-boundary section"
    assert "not exercised" in low or "stub" in low, (
        "the boundary must name what is a stub / not exercised")
    assert "not measured" in low, "the boundary must be able to say NOT MEASURED"


def test_doc_names_the_four_panels():
    text = _doc()
    for name in EXPECTED_PANELS:
        assert name in text, "the doc must name the panel %s" % name


def test_doc_states_the_read_only_boundary_with_no_order_path():
    low = _doc().lower()
    assert "read-only" in low, "the doc must state the read-only boundary"
    assert "no order path" in low, "the doc must state outright that no panel has an order path"


def test_doc_states_no_live_account_was_traded():
    low = _doc().lower()
    assert ("no live account" in low) or ("not traded" in low) or ("never traded" in low), (
        "the boundary must state that no live account was traded")


def test_doc_states_the_block_vs_trade_tradeoff():
    """Ours BLOCKS around news; the category's proven listing TRADES it. Say it, do not paper over it."""
    text = _doc()
    assert "BLOCKS" in text, "the doc must state that the news panel BLOCKS around news"
    assert "TRADES" in text, "the doc must state that the comparator TRADES the news event"


def test_doc_quotes_the_compile_result():
    """The '0 errors, 0 warnings' premise must be backed by a quoted Result line, not asserted."""
    text = _doc()
    assert "0 errors, 0 warnings" in text, (
        "the doc must quote the compile Result line it relies on")
    assert "Result:" in text, "the doc must quote the toolchain's own Result: line"


def test_doc_makes_no_performance_claim():
    problems = ca.audit_file(DOC)
    assert problems == [], problems
    hits = claim_word_hits(_doc(), FORBIDDEN_CLAIM_WORDS)
    assert hits == [], "the doc asserts forbidden claim word(s): %r" % hits


def test_console_module_makes_no_performance_claim():
    problems = ca.audit_file(CONSOLE_SRC)
    assert problems == [], problems


def test_the_claim_word_predicate_has_teeth():
    # A phrase the grounding guard does NOT ban, so this file stays clean while still proving
    # the predicate flags an ASSERTED word and exempts a forbidden/quoted one.
    assert claim_word_hits("The panel is ai-driven.\n", FORBIDDEN_CLAIM_WORDS) == [
        ("ai-driven", "The panel is ai-driven.")]
    assert claim_word_hits("Never write `outperforms` as a fact.\n", FORBIDDEN_CLAIM_WORDS) == []
