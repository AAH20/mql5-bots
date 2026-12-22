"""
Source-level contract for mql5/Panel_News.mq5 — the economic-calendar window panel — and
for its product doc, docs/PRODUCT_PANEL_NEWS.md.

MetaEditor is absent from the fleet's normal path, so the panel cannot be compiled or run
here, and the Strategy Tester cannot run it either: the calendar API is FORBIDDEN in the
tester (FUNCTION_NOT_ALLOWED 4014, Book A §7.3.1). What CAN be proven without a toolchain is
the panel's STRUCTURE and its one non-negotiable display rule, read straight out of the
source:

  * it declares the panel handlers — the init, teardown and chart-event entry points;
  * its object names derive from ChartID(), so two charts running the same source never
    collide on an object name;
  * it never renders a fabricated figure: the literal `NOT MEASURED` is present, so the
    "calendar unreadable" path has a real, visible value and not a 0 or an invented event;
  * it reads the economic calendar through CalendarValueHistory / CalendarValueLast;
  * it passes harness.mq5_lint.lint_mq5 with zero problems.

The DEEPENING (the launchable product's BLOCKED state) adds three rows that turn the veto
into a usable blackout window — when the blackout LIFTS, how many events are holding it, and
which currencies are blocked — plus the cooldown input that defines when a block ends. Each
row is written through a NAMED renderer, and every renderer's unmeasurable path is pinned to
the literal `NOT MEASURED`, so the honesty rule holds row by row rather than in prose. A
pure helper (renderers_missing_not_measured) with its own RED fixture proves that check has
teeth.

These assertions are intentionally source-text assertions: there is no terminal to run the
panel in, so the source IS the artifact under test.

Run: pytest tests/test_panel_news_source.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import os
import re
from typing import List, Optional

from harness import claim_audit as ca
from harness.mq5_lint import lint_mq5

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(REPO_ROOT, "mql5", "Panel_News.mq5")
DOC = os.path.join(REPO_ROOT, "docs", "PRODUCT_PANEL_NEWS.md")

# The one literal a "no calendar data" panel must show instead of a 0 or a made-up event.
NOT_MEASURED = "NOT MEASURED"

# The three product rows the deepened BLOCKED state adds. Each is written through a named
# renderer, so its unmeasurable path can be pinned structurally rather than trusted.
BLACKOUT_RENDERERS = ("LiftLine", "BlackoutLine", "CurrencyLine")

# The comparator this category is priced against (measured, may-use list) and the tradeoff
# the product doc must state rather than paper over.
COMPARATOR_TOKENS = ("News Trade EA", "$347", "272")

# Performance-claim vocabulary that must never appear in the product doc.
_CLAIM_VOCAB = ("profitable", "winner", "outperforms", "institutional-grade", "ai-driven")


def _read(path: str) -> str:
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def _read_doc() -> str:
    """The product doc's text. A missing doc is a real failure, not a skip."""
    assert os.path.isfile(DOC), "the product doc is missing: %s" % DOC
    return _read(DOC)


def _extract_body(src: str, name: str) -> Optional[str]:
    """Brace-matched body of the function `name` (naive counting; adequate for these)."""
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


def renderers_missing_not_measured(src: str, names=BLACKOUT_RENDERERS) -> List[str]:
    """Renderers whose body does not carry the literal NOT MEASURED for the unreadable path.

    A blackout row that cannot be computed must render NOT MEASURED; a renderer with no such
    branch would render a fabricated 0 instead. Returns the offending renderer names.
    """
    guilty: List[str] = []
    for name in names:
        body = _extract_body(src, name)
        if body is None or NOT_MEASURED not in body:
            guilty.append(name)
    return guilty


# ------------------------------------------------------------------ the panel source


def test_the_panel_source_exists():
    assert os.path.isfile(SOURCE), "the panel source is missing: %s" % SOURCE


def test_the_source_is_not_a_stub():
    """Non-vacuity: the assertions below must inspect a real panel, not an empty file."""
    src = _read(SOURCE)
    assert len(src) > 2000, "the panel source is suspiciously small (%d bytes)" % len(src)


def test_declares_the_panel_handlers():
    """A panel that cannot receive events, set up or tear down is not a panel."""
    src = _read(SOURCE)
    for handler in ("OnInit", "OnDeinit", "OnChartEvent"):
        assert re.search(r"\b%s\s*\(" % handler, src), "%s is not declared" % handler


def test_object_prefix_derives_from_chartid():
    """Two charts must never share an object name: the prefix is ChartID()-derived."""
    src = _read(SOURCE)
    assert "ChartID()" in src, "the object prefix must derive from ChartID()"


def test_teardown_deletes_the_objects_it_created():
    """Every object the panel creates must be deleted on teardown, or it leaks on the chart."""
    src = _read(SOURCE)
    assert "ObjectDelete(" in src, "teardown must delete the panel's own objects"


def test_no_calendar_data_renders_not_measured():
    """The literal NOT MEASURED must be present — never a 0 and never a fabricated event."""
    src = _read(SOURCE)
    assert NOT_MEASURED in src, "the panel must render the literal text %r" % NOT_MEASURED


def test_reads_the_economic_calendar():
    src = _read(SOURCE)
    assert ("CalendarValueHistory" in src or "CalendarValueLast" in src), \
        "the panel must read the calendar via CalendarValueHistory/CalendarValueLast"


def test_subscriptions_are_symmetric_if_it_subscribes_at_all():
    """An add with no matching release is an invisible per-chart leak (Book A §6.2.1)."""
    src = _read(SOURCE)
    for add, release in (("MarketBookAdd", "MarketBookRelease"),
                         ("EventSetTimer", "EventKillTimer")):
        if add in src:
            assert release in src, "%s has no matching %s" % (add, release)


def test_passes_the_static_linter_with_zero_problems():
    problems = lint_mq5(SOURCE)
    assert problems == [], "mq5_lint flagged the panel: %s" % problems


# ------------------------------------------------------------------ the BLOCKED state


def test_declares_the_blackout_cooldown_input():
    """The blackout must end at a declared time, not an implicit one: the cooldown is an input."""
    src = _read(SOURCE)
    assert "InpBlackoutMinutes" in src, \
        "the panel must declare InpBlackoutMinutes — when the blackout lifts after a HIGH event"


def test_blocked_state_renders_when_the_blackout_lifts():
    """The product's headline row: a blocked trader needs to know when they may trade again."""
    src = _read(SOURCE)
    assert "blackout lifts in %d min" in src, \
        "the BLOCKED state must render when the blackout lifts"


def test_blocked_state_counts_the_blackout_events():
    """The block must say how many HIGH events are holding it, from the measured count."""
    src = _read(SOURCE)
    assert "blackout events: %d" in src, \
        "the BLOCKED state must render the measured count of holding HIGH events"


def test_blocked_state_names_the_blocked_currencies():
    """Which currencies are blocked is the actionable half of the veto."""
    src = _read(SOURCE)
    assert "blocked currencies: " in src, "the panel must render the blocked currencies"
    assert "CalendarCountryById" in src, \
        "the blocked currencies must come from the calendar country record, not a guess"


def test_every_blackout_row_has_a_not_measured_path():
    """Structural honesty: each new row renders NOT MEASURED when the calendar is unreadable."""
    guilty = renderers_missing_not_measured(_read(SOURCE))
    assert guilty == [], "these renderers carry no NOT MEASURED path: %s" % ", ".join(guilty)


def test_the_not_measured_path_check_has_teeth(tmp_path):
    """Mirror case: a renderer that hardcodes a value must be caught by the same helper."""
    fixture = tmp_path / "Leaky_News.mq5"
    fixture.write_text(
        "string BlackoutLine(const int n)\n  {\n"
        "   return StringFormat(\"blackout events: %d\", n);\n  }\n",
        encoding="utf-8")
    assert renderers_missing_not_measured(_read(str(fixture)), ("BlackoutLine",)) == \
        ["BlackoutLine"]


# ------------------------------------------------------------------ the product doc


def test_product_doc_exists():
    assert os.path.isfile(DOC), "expected the product doc at %s" % DOC


def test_product_doc_declares_the_evidence_boundary():
    """House style: state what is implemented, what is a stub, what is NOT exercised."""
    doc = _read_doc()
    assert "Evidence boundary" in doc, "the doc must declare an evidence boundary section"
    assert NOT_MEASURED in doc, "the evidence boundary must use the NOT MEASURED token"


def test_product_doc_names_the_category_and_comparator():
    doc = _read_doc()
    for token in COMPARATOR_TOKENS:
        assert token in doc, "the doc must name the measured comparator token %r" % token
    assert "news" in doc.lower(), "the doc must name the news/calendar category"


def test_product_doc_states_the_block_vs_trade_tradeoff():
    """Ours BLOCKS around news; the comparator TRADES it. Say it, do not paper over it."""
    doc = _read_doc()
    assert "BLOCKS" in doc, "the doc must state that this product BLOCKS around news"
    assert "TRADES" in doc, "the doc must state that the comparator TRADES the news event"


def test_product_doc_makes_no_performance_claim():
    """No performance claim for any bot — checked against the vocabulary and the auditor."""
    doc = _read_doc()
    low = doc.lower()
    for word in _CLAIM_VOCAB:
        assert word not in low, "the doc asserts a banned performance claim: %r" % word
    assert ca.audit_file(DOC) == [], "the claim auditor flagged the doc: %s" % ca.audit_file(DOC)
