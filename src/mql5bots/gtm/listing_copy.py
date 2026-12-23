"""Buyer-facing ICP section for the MQL5 Market listing FULL DESCRIPTION.

The internal ICP attraction page (dist/ICP_ATTRACTION.html / .pdf) carries ILLUSTRATIVE
commercial arithmetic and links, so it never goes into a listing field, a screenshot or an
upload (Market rules IV.3 money claims, IV.10 external links). This module is the compliant
bridge: one "Who this is for" block per panel, derived from the 8 ICP records in icp.py, with
no figures, no money amounts, no scores, no links and no performance claims.

Each block is appended verbatim to that panel's FULL DESCRIPTION in
  dist/<Panel>/listing.txt            and
  dist/<Panel>/SUBMISSION_PAYLOAD.txt [FIELD 3] FULL DESCRIPTION
and copied into the submission kit paste-page by dist/_generator/build_submission_kits.py
(it parses listing.txt). The internal appendix page in the kit is unchanged and still marked
NOT PART OF THE MQL5 MARKET SUBMISSION AND NOT UPLOADED.

LEAD_ICP maps each panel to the ICPs whose product list (icp.ICPS[...]["products"]) includes
it: Primary ICPs first, then secondary.
"""
from __future__ import annotations

from typing import Dict, List

LEAD_ICP: Dict[str, List[str]] = {
    "Panel_Journal": ["ICP-01", "ICP-05", "ICP-06", "ICP-08"],
    "Panel_Risk": ["ICP-02", "ICP-05", "ICP-06", "ICP-07", "ICP-08"],
    "Panel_News": ["ICP-03", "ICP-06", "ICP-08"],
    "Panel_Enforcement": ["ICP-04", "ICP-06", "ICP-07", "ICP-08"],
}

WHO_THIS_IS_FOR: Dict[str, str] = {
    "Panel_Journal": """Who this is for

A manual trader on a single account who keeps results in a spreadsheet, or keeps none at all. If there is no record of the account's own closed deals to review, this panel is a read-only view of those numbers computed from the deal book itself.

A trading educator or community owner whose students arrive without recorded numbers and who wants a chart window to point at during a review.

A trader who already runs several Market utilities and wants a journal read-out to start the set.

A broker or academy partner that wants to hand its traders a read-only journal panel.

Who this is not for

A trader who wants signals, EA recommendations or a panel that can place orders. The panel is read-only and places nothing. It is not a strategy and makes no performance claim.""",
    "Panel_Risk": """Who this is for

A trader on a prop-firm evaluation or funded account with a daily-loss or maximum-drawdown cap, who wants to see the risk amount, the risk-first position size, the exposure, the margin estimate and the money at stop on the chart. The live unrealised row names a loss as Unrealised P/L: LOSS and shows its value rather than a bare negative.

An educator or coach enforcing a risk rule who wants the account's own risk numbers on the chart instead of a student's screenshot.

A small funded-account desk that wants the same read-out per trader.

Who this is not for

A trader who wants an auto-close tool or a trade manager, or who wants a profit forecast. The panel is read-only: it sizes no position on the account and holds no risk budget. It is not a signal, not an Expert Advisor that trades and not a strategy; it makes no performance claim.""",
    "Panel_News": """Who this is for

A systematic trader or EA user whose trading plan says no trading around high-importance economic events, and who wants the terminal's own economic calendar read out on the chart: whether the market is inside a blackout window, when the window lifts and which currencies hold it.

A trader who was stopped out around a release and wants that window visible on the chart the next time.

Who this is not for

A trader who wants a news filter that blocks orders. The panel is read-only and places nothing. It is not a signal and makes no performance claim.""",
    "Panel_Enforcement": """Who this is for

A signal provider, EA vendor or trading-room operator who is asked why the system did not trade, and who needs an on-chart enforcement record: the refusals, the rule each names, the gate's own reason string and the record identity.

A small funded-account desk that wants a refusal record it can point at during a review.

Who this is not for

A buyer who wants a certification, a regulator attestation or a seal verified by the panel. The panel shows the verify line only, is read-only and makes no performance claim.""",
}


def section(product: str) -> str:
    """The listing-safe ICP block for ``product`` (raises KeyError for unknown panels)."""
    return WHO_THIS_IS_FOR[product]
