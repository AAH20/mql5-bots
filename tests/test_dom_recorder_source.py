"""TDD contract for the L6 Depth-of-Market recorder: mql5/DOM_Recorder.mq5.

WHY THIS IS A SOURCE-TEXT CONTRACT
-----------------------------------
MetaEditor is not on the fleet's default path, and Depth of Market cannot run in the
Strategy Tester at all (MQL5 Programming for Traders §6.2.1, p1136). There is therefore no
runtime this suite can exercise: the recorder is the ONLY route to capturing a book for
offline replay, so its correctness is pinned statically, straight out of its source.

The assertions below are exactly the properties the artifact must hold:

  * subscription is SYMMETRIC — MarketBookAdd in OnInit is mirrored by MarketBookRelease in
    OnDeinit. MQL5 keeps a per-chart subscription counter that cannot be read back, so an
    unmatched add is an invisible leak that survives OnDeinit;
  * the DOM event handler (OnBookEvent) and the book read (MarketBookGet) are both present;
  * the BOOK-REF provenance line names the exact book section and page;
  * the source states plainly that DOM is unavailable in the tester;
  * harness.mq5_lint.lint_mq5 reports ZERO problems.

Run: pytest tests/test_dom_recorder_source.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import os
import re

from harness.mq5_lint import lint_mq5

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MQL5_DIR = os.path.join(REPO_ROOT, "mql5")
EA_PATH = os.path.join(MQL5_DIR, "DOM_Recorder.mq5")

# The exact provenance line the artifact must carry.
BOOK_REF_LINE = "// BOOK-REF: MQL5 Programming for Traders 6.2.1 p1136"


def _source() -> str:
    with open(EA_PATH, "r", encoding="utf-8") as fh:
        return fh.read()


def _body(src: str, name: str) -> str:
    """Brace-matched body of function `name`, or '' when it is absent.

    Naive brace counting (comments/strings are not lexed) — adequate for the handlers this
    suite inspects, which carry no brace-bearing literals.
    """
    m = re.search(r"\b%s\s*\(" % re.escape(name), src)
    if m is None:
        return ""
    open_brace = src.find("{", m.end())
    if open_brace < 0:
        return ""
    depth = 0
    for i in range(open_brace, len(src)):
        ch = src[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return src[open_brace + 1:i]
    return ""


# ------------------------------------------------------------------ the file exists

def test_source_exists():
    assert os.path.exists(EA_PATH), "the L6 DOM recorder source is missing: %s" % EA_PATH


# ------------------------------------------------------------------ symmetric subscription

def test_subscription_calls_are_both_present():
    """Symmetry: an add with no matching release is an unreadable, unkillable leak."""
    src = _source()
    assert "MarketBookAdd" in src, "MarketBookAdd must be present to subscribe"
    assert "MarketBookRelease" in src, "MarketBookRelease must be present to unsubscribe"


def test_subscribe_is_inside_oninit():
    assert "MarketBookAdd" in _body(_source(), "OnInit"), \
        "MarketBookAdd must run in OnInit, where the subscription is set up"


def test_unsubscribe_mirrors_subscribe_inside_ondeinit():
    """The release must sit in OnDeinit — the exact inverse of the add in OnInit."""
    body = _body(_source(), "OnDeinit")
    assert "MarketBookRelease" in body, \
        "MarketBookRelease must run in OnDeinit so the subscription is released"


# ------------------------------------------------------------------ DOM event + book read

def test_onbookevent_handler_is_present():
    assert "OnBookEvent" in _source(), "the DOM event handler OnBookEvent must be declared"


def test_marketbookget_is_present():
    assert "MarketBookGet" in _source(), "the book must be read with MarketBookGet"


def test_onbookevent_actually_records_a_snapshot():
    """The handler must do the work, not merely exist."""
    body = _body(_source(), "OnBookEvent")
    assert "RecordSnapshot" in body, \
        "OnBookEvent must call RecordSnapshot so each event persists a record"


# ------------------------------------------------------------------ provenance

def test_book_ref_line_is_present():
    assert BOOK_REF_LINE in _source(), \
        "the exact BOOK-REF provenance line must be present: %r" % BOOK_REF_LINE


def test_book_ref_names_the_section_and_page():
    src = _source()
    assert "6.2.1" in src, "the BOOK-REF must name section 6.2.1"
    assert "1136" in src, "the BOOK-REF must name page 1136"


# ------------------------------------------------------------------ tester unavailability

def test_states_plainly_that_dom_is_unavailable_in_the_tester():
    lowered = _source().lower()
    assert "tester" in lowered, "the source must mention the Strategy Tester"
    assert ("not available" in lowered or "unavailable" in lowered), \
        "the source must state plainly that DOM is unavailable in the tester"


# ------------------------------------------------------------------ shape / persistence

def test_declares_property_and_required_handlers():
    src = _source()
    assert re.search(r"(?m)^\s*#property\b", src), "at least one #property is required"
    assert "int OnInit(" in src, "OnInit must be declared"
    assert "void OnDeinit(" in src, "OnDeinit must be declared"


def test_persists_snapshots_through_the_file_api():
    src = _source()
    assert "FileOpen(" in src, "the capture file must be opened with FileOpen"
    assert "FileWrite(" in src, "records must be written with FileWrite"
    assert "FileClose(" in src, "the capture file must be closed with FileClose"


def test_writes_one_record_per_event():
    """The write must live in the per-event snapshot path, not somewhere incidental."""
    body = _body(_source(), "RecordSnapshot")
    assert "FileWrite(" in body, "RecordSnapshot must write exactly one record per event"


# ------------------------------------------------------------------ static gate

def test_no_blocking_sleep_and_no_unbounded_loop():
    src = _source()
    assert "Sleep(" not in src, "a recorder must never block on Sleep("
    assert not re.search(r"\bwhile\s*\(\s*true\s*\)|\bfor\s*\(\s*;\s*;\s*\)", src), \
        "an unbounded loop is forbidden"


def test_lint_mq5_returns_zero_problems():
    assert lint_mq5(EA_PATH) == [], \
        "the static gate must pass with zero problems: %r" % (lint_mq5(EA_PATH),)
