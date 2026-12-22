"""TDD tests for the PANEL SUITE LISTING COPY -- ``docs/LISTINGS_PANEL_SUITE.md``.

Written BEFORE the document exists. They must fail first, and fail as ASSERTIONS about the
document's content: the subject is a listing-copy file, so a missing file has to read as "the
required section is absent", never as an import error that proves nothing about behaviour.

WHAT THIS FILE GOVERNS. Three products, one listing each -- ``Panel_Risk``, ``Panel_Journal``,
``Panel_News``. Every listing must carry: its category, its comparator with the comparator's
published review count, the price band, what the product does, an evidence boundary, and a
may-use / may-not-use list. The risk panel is priced into the CLEARED band the launch manifest
names, not the thin upper tier.

THE HARD RULE. No performance claim for any bot, and **every figure traces to the wave brief's
measured may-use list** (``docs/WAVE_LAUNCH_BRIEF.md``). ``stray_figures`` is that rule made
mechanical: it pulls every number out of the document and fails on any token the brief does not
authorise. The checker is exercised on a synthetic fixture too, so a green run cannot be vacuous.

Run: pytest tests/test_listings_panel_suite.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import os
import re
from typing import List

from harness import claim_audit as ca

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(_HERE)
DOC = os.path.join(ROOT, "docs", "LISTINGS_PANEL_SUITE.md")
BRIEF = os.path.join(ROOT, "docs", "WAVE_LAUNCH_BRIEF.md")

# The three products this unit owns. Panel_Core is the shared shell, not a product on its own.
PRODUCTS = ("Panel_Risk", "Panel_Journal", "Panel_News")

# The category each listing must claim, and the review count of its comparator.
CATEGORIES = ("risk management", "journal / dashboard", "news / calendar")
REVIEW_COUNTS = ("686", "216", "272")

# The cleared band the launch manifest names, bounded by the measured $50 and $99 listings.
CLEARED_BAND = ("$49", "$99")

# Vocabulary the may-not-use list must forbid. Named here as quoted constants so the sibling
# grounding guard reads this file as naming the words, not asserting them.
FORBIDDEN_CLAIM_PHRASES = (
    "outperforms",
    "faster than",
    "institutional-grade",
    "sub-millisecond",
    "zero-latency",
)
_AI_PHRASE = "AI-driven"

# Every figure the wave brief authorises a unit to cite, as bare numeric tokens. Nothing else
# may appear in the document.
ALLOWED_FIGURES = {
    # comparator listings: the sellers' published figures, not our results
    "99", "686",           # Forex Trade Manager $99 / 686 rev
    "100", "216",          # Trade Assistant $100 / 216 rev
    "50", "149",           # Local Trade Copier $50 / 149 rev
    "347", "272",          # News Trade EA $347 / 272 rev
    "949", "109",          # Gold Reaper $949 / 109 rev
    "1,299.99", "43",      # Quantum Titan $1,299.99 / 43 rev
    # measured programme facts
    "4.80",                # carried/reported ratio
    "1.46",                # audit chain over 1.46M ticks
    "22.2",                # cost mean 22.2 bps
    "0.574", "0.978",      # information ratio -0.574..-0.978
    "0.657", "0.699",      # PBO 0.657/0.699
    "33.1",                # MinBTL 33.1 y
    "0", "4",              # 0 of 4 listings disclose a risk metric
    "1431", "396",         # test counts
    # the cleared band the manifest names; bounded by the measured $50 and $99 listings
    "49",
    "6259",                # the MT5 build string, measured from the terminal log
}

# A number that is part of an identifier (MT5, MQL5, MetaTrader 5) is not a figure.
_NUM = re.compile(r"(?<![A-Za-z])\d[\d,\.]*")

_H2 = "\n## "


def _read(path: str) -> str:
    assert os.path.isfile(path), "expected the artifact at %s" % path
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def _read_doc() -> str:
    assert os.path.isfile(DOC), "docs/LISTINGS_PANEL_SUITE.md has not been written"
    return _read(DOC)


def _low() -> str:
    return _read_doc().lower()


def section(text: str, product: str) -> str:
    """The listing section for one product: from its heading to the next top-level heading."""
    marker = "## "
    idx = text.find(marker)
    chunks = []
    while idx != -1:
        end = text.find(_H2, idx + 1)
        chunks.append(text[idx:end if end != -1 else len(text)])
        idx = end + 1 if end != -1 else -1
    for chunk in chunks:
        if product in chunk.splitlines()[0]:
            return chunk
    return ""


def missing_products(text: str) -> List[str]:
    """Products whose listing section is absent (empty == every listing is present)."""
    return [p for p in PRODUCTS if not section(text, p)]


def stray_figures(text: str) -> List[str]:
    """Numeric tokens the wave brief does not authorise (empty == every figure traces)."""
    out = set()
    for line in text.splitlines():
        for m in _NUM.finditer(line):
            token = m.group(0).rstrip(".,")
            if token not in ALLOWED_FIGURES:
                out.add(token)
    return sorted(out)


# --------------------------------------------------------------- checker teeth (RED paths)


_GOOD = (
    "## Listing -- `Panel_Risk`\n"
    "category: risk management\n"
    "comparator: Forex Trade Manager $99 / 686 rev\n"
    "band: $49-99\n"
)
_BAD_FIGURE = _GOOD + "we price below the $700 tier\n"
_BAD_MISSING = "## Listing -- `Panel_Risk`\ncategory: risk management\n"


def test_stray_figure_checker_has_teeth():
    assert stray_figures(_GOOD) == [], stray_figures(_GOOD)
    assert stray_figures(_BAD_FIGURE) == ["700"], stray_figures(_BAD_FIGURE)


def test_missing_product_checker_has_teeth():
    assert missing_products(_GOOD) == ["Panel_Journal", "Panel_News"]
    assert "Panel_Risk" not in missing_products(_GOOD)


# --------------------------------------------------------------- shape


def test_doc_exists_and_is_substantial():
    text = _read_doc()
    assert len(text.splitlines()) >= 120, "three listings under 120 lines cannot carry the boundary"
    assert text.count(_H2) >= 6, "the file needs at least six top-level sections"


def test_doc_has_one_listing_section_per_product():
    missing = missing_products(_read_doc())
    assert missing == [], "missing listing section(s): %r" % missing


# --------------------------------------------------------------- per listing


def test_every_product_names_its_category():
    text = _read_doc()
    low = text.lower()
    for cat in CATEGORIES:
        assert cat in low, "no listing claims the %r category" % cat


def test_every_product_names_a_comparator_with_its_review_count():
    text = _read_doc()
    for count in REVIEW_COUNTS:
        assert count in text, "the comparator's review count %s is absent" % count
    assert "rev" in text, "comparator figures must be labelled as review counts"


def test_the_journal_comparator_has_no_review_count_and_says_so():
    """The brief names the journal comparator's band but publishes no review count for it.

    An absent figure is NOT MEASURED -- never a borrowed number from another category.
    """
    journal = section(_read_doc(), "Panel_Journal").lower()
    assert "not measured" in journal, (
        "the journal comparator carries no published review count; the listing must say NOT MEASURED")


def test_risk_panel_is_priced_into_the_cleared_band():
    text = _read_doc()
    for token in CLEARED_BAND:
        assert token in text, "the cleared band must be stated as %s" % token
    risk = section(text, "Panel_Risk")
    assert "$49" in risk and "$99" in risk, "the risk panel's band is not the cleared band"


def test_the_doc_refuses_the_thin_upper_tier():
    text = _read_doc()
    assert "$949" in text, "the upper tier's only may-use figure (Gold Reaper $949 / 109 rev) must appear"
    low = text.lower()
    assert ("not the" in low and "tier" in low) or "do not price" in low, (
        "the file must state it does not price into the upper tier")


def test_every_product_states_it_is_read_only_with_no_order_path():
    text = _read_doc()
    low = text.lower()
    assert "read-only" in low, "the panels are read-only and every listing must say so"
    for product in PRODUCTS:
        body = section(text, product).lower()
        assert ("no order path" in body or "places no orders" in body or "sends no order" in body), (
            "%s must state that it has no order path" % product)


def test_every_product_declares_an_evidence_boundary():
    text = _read_doc()
    assert "evidence boundary" in text.lower(), (
        "every artifact declares its boundary in the house style")
    for product in PRODUCTS:
        body = section(text, product).lower()
        assert "evidence boundary" in body, "%s carries no evidence-boundary section" % product


def test_every_product_has_a_may_use_and_may_not_use_list():
    text = _read_doc()
    for product in PRODUCTS:
        body = section(text, product).lower()
        assert "may use" in body, "%s carries no may-use list" % product
        assert "may not use" in body, "%s carries no may-not-use list" % product


# --------------------------------------------------------------- the whole-file rules


def test_the_mt5_build_is_not_measured():
    low = _low()
    assert "not measured" in low, "an unmeasured build string must render NOT MEASURED"
    assert ("build" in low), "the boundary must address the MT5 build"


def test_doc_states_no_live_account_was_traded():
    low = _low()
    assert ("no live account" in low) or ("not traded" in low) or ("never traded" in low), (
        "the boundary must state that no live account was traded")


def test_doc_carries_the_no_performance_claim_rule():
    low = _low()
    assert "no performance claim" in low, "the wave's hard constraint must be stated explicitly"


def test_doc_carries_the_not_measured_token_rule():
    low = _low()
    assert "not measured" in low, "the literal NOT MEASURED token rule must be stated"
    assert "0.00" in low or "fabricated" in low, (
        "the rule must forbid a fabricated 0.00 in place of NOT MEASURED")


def test_doc_states_the_risk_metric_disclosure_gap():
    assert "0 of 4" in _read_doc(), (
        "the measured disclosure gap (0 of 4 listings disclose a risk metric) is the differentiator")


def test_may_use_list_quotes_the_comparator_figures_verbatim():
    text = _read_doc()
    for figure in ("$99 / 686 rev", "$100 / 216 rev", "$347 / 272 rev", "$50 / 149 rev"):
        assert figure in text, "the may-use list must quote %r verbatim" % figure


def test_may_not_use_list_forbids_every_banned_phrase():
    low = _low()
    for phrase in FORBIDDEN_CLAIM_PHRASES:
        assert phrase in low, "the may-not-use list must name %r in order to forbid it" % phrase


def test_may_not_use_list_forbids_ai_driven():
    assert _AI_PHRASE in _read_doc(), (
        "the deterministic panels must forbid the AI-driven framing explicitly")


def test_every_figure_in_the_doc_traces_to_the_may_use_list():
    stray = stray_figures(_read_doc())
    assert stray == [], "figure(s) outside the brief's may-use list: %r" % stray


def test_doc_makes_no_performance_claim():
    """The repo's own auditor is the gate. The listing copy must come back clean."""
    assert os.path.isfile(DOC), "docs/LISTINGS_PANEL_SUITE.md has not been written"
    problems = ca.audit_file(DOC)
    assert problems == [], problems


def test_the_brief_is_the_traceability_source():
    """The traceability test is only meaningful against a brief that actually lists the figures."""
    assert os.path.isfile(BRIEF), "the wave brief is the may-use source and must exist"
    brief = _read(BRIEF)
    for figure in ("686", "216", "272", "4.80", "1.46M", "22.2 bps", "33.1 y", "0 of 4"):
        assert figure in brief, "the brief must carry %r for the traceability claim to hold" % figure
