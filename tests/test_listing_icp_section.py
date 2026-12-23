"""The listing layer of the ICP page: a buyer-facing 'Who this is for' block in each
panel's listing.txt FULL DESCRIPTION and SUBMISSION_PAYLOAD FIELD 3.

The full ICP attraction page (with ILLUSTRATIVE money and growth arithmetic) stays
internal: Market rule IV.3 forbids money/profit figures and IV.10 forbids external
links. These tests pin the compliant translation (listing_copy.py) into the bundles
and pin the mapping back to the 8 ICP records.
"""
from __future__ import annotations

import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for _p in (os.path.join(_ROOT, "src"), _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.gtm import listing_copy as lc  # noqa: E402
from mql5bots.gtm.icp import ICPS  # noqa: E402

SEP = "=" * 72
PANELS = ("Panel_Journal", "Panel_Risk", "Panel_News", "Panel_Enforcement")


def _read(*parts):
    with open(os.path.join(_ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


def _field(text, field, nxt):
    head = "[" + field + "]\n" + SEP + "\n"
    a = text.index(head) + len(head)
    b = text.index("\n" + SEP + "\n[" + nxt, a)
    return text[a:b].strip()


def test_every_panel_listing_carries_the_who_this_is_for_block():
    for p in PANELS:
        full = _field(_read("dist", p, "listing.txt"), "FULL DESCRIPTION", "CATEGORY")
        block = lc.section(p)
        assert "Who this is for" in block and "Who this is not for" in block
        assert full.rstrip().endswith(block.rstrip()), p


def test_payload_field_3_matches_the_listing_full_description():
    for p in PANELS:
        full = _field(_read("dist", p, "listing.txt"), "FULL DESCRIPTION", "CATEGORY")
        pay = _read("dist", p, "SUBMISSION_PAYLOAD.txt")
        m = re.search(r"\[FIELD 3\] FULL DESCRIPTION\n=+\n", pay)
        assert m, p
        tail = pay[m.end():]
        mm = re.search(r"\n=+\n\[FIELD 4\]", tail)
        assert mm, p
        assert tail[:mm.start()].strip() == full, p


def test_block_is_listing_safe_no_figures_no_links_no_internal_words():
    for p, block in lc.WHO_THIS_IS_FOR.items():
        assert block.isascii(), p
        assert not re.search(r"\d", block), (p, "digit in listing block")
        for bad in ("$", "%", "http", "www.", "ICP-", "Attraction", "attraction",
                    "ILLUSTRATIVE", "illustrative", "growth", "squad", "score",
                    "revenue", "pipeline", "page"):
            assert bad not in block, (p, bad)


def test_lead_icp_mapping_matches_the_icp_product_lists():
    by = {icp["id"]: icp for icp in ICPS}
    assert set(lc.LEAD_ICP) == set(PANELS)
    for p, ids in lc.LEAD_ICP.items():
        assert ids and len(set(ids)) == len(ids), p
        for cid in ids:
            assert p in by[cid]["products"], (p, cid)
        named = {icp["id"] for icp in ICPS if p in icp["products"]}
        assert named == set(ids), (p, named ^ set(ids))


def test_internal_appendix_remains_marked_not_uploaded():
    for p in PANELS:
        kit = _read("dist", p, p + "_SUBMISSION_KIT.html")
        assert "NOT PART OF THE MQL5 MARKET SUBMISSION AND NOT UPLOADED" in kit, p
        assert "Appendix - ICP attraction page (internal, illustrative)" in kit, p
