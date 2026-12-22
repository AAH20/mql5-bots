"""S5 — panel property-block conformance.

Two defects were found in the five on-chart panel sources (`mql5/Panel_*.mq5`):

1. A ``#property link`` pointing at an external site (``https://a2zsoc.com``).
   MQL5 Market rule §IV.10 states the Product "must not ... Include links to
   third-party resources. All necessary information should be provided on the
   mql5.com website", and names the exact pattern at issue:
   "Custom panels with links to third-party resources, broker affiliate links,
   etc.".  These panels are custom panels.  A link property that does not point
   at the mql5.com website is therefore a removal risk.  The rule provides no
   carve-out for a seller's own commercial site, so the only conforming link is
   an mql5.com URL.

2. Two ``#property copyright`` lines in one file.  A property block carries one
   copyright value; a second line is a defect.  The family-canonical value
   (the one the single-copyright siblings Panel_Risk and Panel_Enforcement
   carry, and the seller entity named throughout docs/) is
   "Apex Growth Systems LLC".

These tests read the sources, not the compiled artefacts: the fix is a source
edit plus a recompile (proven separately by the S5 build record).
"""

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PANELS = sorted((REPO / "mql5").glob("Panel_*.mq5"))

COPYRIGHT_RE = re.compile(r'^[ \t]*#property[ \t]+copyright\b', re.MULTILINE)
LINK_RE = re.compile(r'^[ \t]*#property[ \t]+link[ \t]+"([^"]*)"', re.MULTILINE)

CANONICAL_COPYRIGHT = "Apex Growth Systems LLC"
MQL5_HOST = "https://www.mql5.com"


def test_all_five_panels_are_discovered():
    """Guard: the suite must actually be looking at the five panel sources."""
    assert [p.name for p in PANELS] == [
        "Panel_Core.mq5",
        "Panel_Enforcement.mq5",
        "Panel_Journal.mq5",
        "Panel_News.mq5",
        "Panel_Risk.mq5",
    ]


@pytest.mark.parametrize("panel", PANELS, ids=lambda p: p.name)
def test_at_most_one_copyright_property(panel):
    text = panel.read_text(encoding="utf-8")
    hits = COPYRIGHT_RE.findall(text)
    assert len(hits) <= 1, (
        f"{panel.name}: found {len(hits)} '#property copyright' lines; "
        "a property block carries exactly one"
    )


@pytest.mark.parametrize("panel", PANELS, ids=lambda p: p.name)
def test_copyright_value_is_canonical(panel):
    text = panel.read_text(encoding="utf-8")
    values = re.findall(
        r'^[ \t]*#property[ \t]+copyright[ \t]+"([^"]*)"', text, re.MULTILINE
    )
    assert values == [CANONICAL_COPYRIGHT], (
        f"{panel.name}: copyright value(s) {values!r}; expected exactly "
        f"[{CANONICAL_COPYRIGHT!r}]"
    )


@pytest.mark.parametrize("panel", PANELS, ids=lambda p: p.name)
def test_link_property_conforms_to_iv10(panel):
    text = panel.read_text(encoding="utf-8")
    for url in LINK_RE.findall(text):
        assert url.startswith(MQL5_HOST), (
            f"{panel.name}: #property link {url!r} is a third-party resource; "
            "§IV.10 forbids links to third-party resources in a custom panel "
            "(only the mql5.com website is sanctioned)"
        )
