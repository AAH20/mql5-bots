"""TDD tests for the book citation registry (evidence.book_ref).

Written BEFORE the implementation. They must fail first: the module does not exist,
so the import below raises ModuleNotFoundError for the RIGHT reason.

A design claim must trace to a page, not to a recollection.
"""
from __future__ import annotations

import os
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(_HERE)
for _p in (REPO_ROOT, os.path.join(REPO_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.evidence import book_ref

DOCS = ("mql5", "nn")


# --------------------------------------------------------------------- BookRef shape

def test_bookref_carries_doc_heading_page_and_why():
    r = book_ref.BookRef("mql5", "6.4.7 ...", 1178, "sizing")
    assert (r.doc, r.heading, r.page, r.why) == ("mql5", "6.4.7 ...", 1178, "sizing")


def test_bookref_is_frozen():
    r = book_ref.BookRef("mql5", "h", 1, "w")
    with pytest.raises(Exception):
        r.page = 2  # type: ignore[misc]


def test_doc_is_restricted_to_mql5_or_nn():
    for bad in ("nnn", "MQL5", "other", ""):
        with pytest.raises(Exception):
            book_ref.BookRef(bad, "h", 1, "w")


def test_a_non_positive_page_is_rejected():
    for bad in (0, -1):
        with pytest.raises(Exception):
            book_ref.BookRef("mql5", "h", bad, "w")


# --------------------------------------------------------------------- BOOK_REFS content

def test_book_refs_is_non_empty():
    assert len(book_ref.BOOK_REFS) >= 4


def test_every_ref_has_a_positive_page():
    for r in book_ref.BOOK_REFS:
        assert isinstance(r.page, int) and r.page > 0, r


def test_every_ref_doc_is_mql5_or_nn():
    for r in book_ref.BOOK_REFS:
        assert r.doc in DOCS, r


def test_every_ref_states_a_why():
    for r in book_ref.BOOK_REFS:
        assert r.why.strip(), r


def test_the_required_verified_anchors_are_present():
    required = {
        ("mql5", "6.4.7 Margin calculation for a future order: OrderCalcMargin", 1178),
        ("mql5", "7.1.10 Application of graphic resources in trading", 1616),
        ("mql5", "6.2.1 Managing subscriptions to Depth of Market events", 1136),
        ("nn", "7.2 Developing an Expert Advisor template using MQL5", 654),
    }
    have = {(r.doc, r.heading, r.page) for r in book_ref.BOOK_REFS}
    assert required <= have, required - have


def test_the_dom_ref_why_mentions_tester():
    dom = book_ref.find_ref("Depth of Market")
    assert dom.doc == "mql5" and dom.page == 1136
    assert "tester" in dom.why.lower()


def test_the_nn_ref_why_mentions_money_management():
    nn = book_ref.find_ref("Expert Advisor template")
    assert nn.doc == "nn" and nn.page == 654
    assert "money management" in nn.why.lower()


def test_the_margin_ref_why_mentions_order_calc_margin():
    r = book_ref.find_ref("OrderCalcMargin")
    assert r.doc == "mql5" and r.page == 1178
    assert "ordercalcmargin" in r.why.lower().replace(" ", "")


# --------------------------------------------------------------------- refs_for

def test_refs_for_returns_only_that_doc():
    for doc in DOCS:
        got = book_ref.refs_for(doc)
        assert got, doc
        assert all(r.doc == doc for r in got)


def test_refs_for_rejects_an_unknown_doc():
    with pytest.raises(Exception) as ei:
        book_ref.refs_for("nope")
    assert "nope" in str(ei.value)


# --------------------------------------------------------------------- find_ref

def test_find_ref_is_case_insensitive():
    a = book_ref.find_ref("margin calculation")
    b = book_ref.find_ref("MARGIN CALCULATION")
    c = book_ref.find_ref("Margin Calculation")
    assert a == b == c


def test_find_ref_matches_a_substring_not_just_the_whole_heading():
    r = book_ref.find_ref("graphic resources")
    assert r.page == 1616


def test_find_ref_raises_when_nothing_matches():
    with pytest.raises(Exception) as ei:
        book_ref.find_ref("this heading does not exist in either book")
    assert "this heading does not exist" in str(ei.value)
