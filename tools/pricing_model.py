#!/usr/bin/env python3
"""pricing_model.py -- the WAVE_MARKET pricing decision, read off the live band.

WHAT THIS IS. One price per product, taken from the CATEGORY BAND the live MQL5
Market listings establish -- never from the amount of work in the product. A buyer
compares within a category, so the band is the category's, not ours.

THE HARD PART. A brand-new listing has ZERO reviews. It cannot price at the top of
the band on day one, because the top of the band is the price the TOP-REVIEWED
listings clear at. Every entry price below therefore sits BELOW the modal, and the
modal is the price a listing EARNS TOWARD, not the price it opens at.

COMMISSION MATHS, from the marketplace's own rules (re-verified live):
  * rule VII.4 -- a flat 20% commission is charged on each sale (100 -> 80);
  * rule IV.13 -- "$30" is the MINIMUM PRICE of a paid product, NOT a minimum
    commission. The common misreading ("20%, but at least $30 fee") is wrong: at
    $100 the fee is $20 and the seller nets $80, exactly as the brief states.
  * rule IV.12 -- a product may also be distributed at no cost (free).

Run:
    /usr/bin/python3 tools/pricing_model.py            # print + write M6.json
    /usr/bin/python3 tools/pricing_model.py --json     # print the record only
"""
from __future__ import annotations

import argparse
import json
import os
from typing import Dict, List

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(REPO_ROOT, "out", "wave_market")
OUT_PATH = os.path.join(OUT_DIR, "M6.json")

# ---------------------------------------------------------------------------
# THE LIVE BAND (measured on the MQL5 utility category page; re-verified live).
#
# Tier A -- volume utilities: $39-$149.
#   Forex Trade Manager MT5      4.98 (686)   $99     <- modal, top-reviewed
#   Trade Assistant MT5          4.43 (216)   $100    <- modal, top-reviewed
#   Local Trade Copier EA MT5    4.94 (149)   $50     <- the cleared FLOOR
#   Telegram to MT5 MultiChannel 4.65 (20)    $129.99
# The MODAL price among the top-reviewed is $99-$100. A listing with no reviews
# does not open there.
# ---------------------------------------------------------------------------
TIER_A_LOW = 39          # band floor
TIER_A_HIGH = 149        # band ceiling
MODAL_LOW = 99           # modal price among the top-reviewed (Forex Trade Manager)
MODAL_HIGH = 100         # modal price among the top-reviewed (Trade Assistant)
CLEARED_FLOOR = 49       # where a zero-review listing enters the cleared band
MARKET_FLOOR = 30        # rule IV.13: minimum PRICE of a paid product

# rule VII.4 -- flat commission, and the rule IV.13 floor.
COMMISSION_RATE = 0.20

# The band's measured anchors, quoted verbatim as the sellers' published figures.
ANCHORS = (
    "Forex Trade Manager MT5 4.98 (686) $99",
    "Trade Assistant MT5 4.43 (216) $100",
    "Local Trade Copier EA MT5 4.94 (149) $50",
    "Telegram to MT5 MultiChannel Copier 4.65 (20) $129.99",
)


def fee_at(price: float) -> float:
    """Commission on one sale at a flat 20% (rule VII.4)."""
    return round(price * COMMISSION_RATE, 2)


def net_at(price: float) -> float:
    """What the seller keeps on one sale. 100 -> 80."""
    return round(price * (1.0 - COMMISSION_RATE), 2)


def commission_row(price: float) -> Dict[str, object]:
    """One row of the commission table, for a candidate price."""
    return {"price_usd": price, "commission_usd": fee_at(price), "net_usd": net_at(price)}


# ---------------------------------------------------------------------------
# ONE PRICE PER PRODUCT. Each entry is BELOW the $99-$100 modal on purpose: a
# zero-review listing earns toward the modal, it does not open there.
# ---------------------------------------------------------------------------
PRODUCTS: List[Dict[str, object]] = [
    {
        "name": "Panel_Risk",
        "role": "flagship",
        "category": "risk management",
        "category_volume_reviews": 686,
        "nearest_comparators": [
            "Forex Trade Manager $99 / 686 rev",
            "Trade Assistant $100 / 216 rev",
            "Local Trade Copier $50 / 149 rev",
        ],
        "band_usd": [CLEARED_FLOOR, MODAL_LOW],
        "entry_usd": 49,
        "entry_reason": (
            "Highest-volume category measured (686 reviews). The cleared band is $49-$99, "
            "floored by Local Trade Copier $50 / 149 rev and topped by the $99-$100 modal "
            "(Forex Trade Manager $99 / 686 rev, Trade Assistant $100 / 216 rev). A listing "
            "with zero reviews has no traction to justify the modal, so it enters at the "
            "cleared floor, $49 -- the bottom of the band that has transactions in it -- and "
            "earns upward."
        ),
        "moves_it_up": (
            "Traction, measured by the marketplace: review count first, demo downloads the "
            "stronger signal where shown. The differentiator that shortens the climb is the "
            "enforcement-record artifact -- a tamper-evident record the guard FIRED, which no "
            "Tier A or Tier B listing carries."
        ),
        "ladder": [
            {"rule": "enter", "price_usd": 49},
            {"rule": "review base reaches the low tens", "price_usd": 79},
            {"rule": "review base approaches the smaller incumbent (Local Trade Copier 149)", "price_usd": 99},
        ],
    },
    {
        "name": "Panel_Journal",
        "role": "acquisition surface",
        "category": "journal / dashboard",
        "category_volume_reviews": None,
        "nearest_comparators": [
            "the journal / dashboard band ~$50-$100 (the brief publishes no review count)",
        ],
        "band_usd": [TIER_A_LOW, MODAL_LOW],
        "entry_usd": 39,
        "entry_reason": (
            "The lowest-volume of the three categories (~$50-$100 band; the brief publishes no "
            "review count for its comparator). It is the acquisition surface, so it takes the "
            "Tier A floor, $39 -- the lowest paid point above the $30 minimum price -- to buy "
            "the trial that pulls a user toward the paid tiers."
        ),
        "moves_it_up": (
            "Review count. A paid floor accrues reviews a $0 listing cannot ladder from; if the "
            "goal were pure acquisition the listing could instead be free (rule IV.12 allows "
            "it), at the cost of the ladder."
        ),
        "ladder": [
            {"rule": "enter", "price_usd": 39},
            {"rule": "review base reaches the low tens", "price_usd": 49},
            {"rule": "review base reaches the mid tens", "price_usd": 79},
        ],
    },
    {
        "name": "Panel_News",
        "role": "defensive counterpart",
        "category": "news / calendar",
        "category_volume_reviews": 272,
        "nearest_comparators": ["News Trade EA $347 / 272 rev"],
        "band_usd": [79, 347],
        "entry_usd": 79,
        "entry_reason": (
            "The category anchors high -- News Trade EA $347 / 272 rev -- but this is the "
            "harder sell: it BLOCKS around the release where the comparator TRADES it. Zero "
            "reviews plus a harder sell cap the entry below the $99-$100 modal: $79, above the "
            "cleared floor ($49) because the category anchors higher, below the modal because "
            "there is no traction to justify it, and well under the $347 anchor."
        ),
        "moves_it_up": (
            "Review count and the honest-inversion copy (blocks vs trades). The climb is gated "
            "on reviews; the $347 anchor is a destination, not an opening price."
        ),
        "ladder": [
            {"rule": "enter", "price_usd": 79},
            {"rule": "review base reaches the low tens", "price_usd": 99},
            {"rule": "review base reaches the mid tens", "price_usd": 149},
            {"rule": "review base approaches the comparator (News Trade EA 272)", "price_usd": 347},
        ],
    },
    {
        "name": "System_A_and_System_B (governance chassis + verification report)",
        "role": "tool / plumbing for EA authors",
        "category": "utilities (developer tool)",
        "category_volume_reviews": None,
        "nearest_comparators": ["the Tier A utility band $39-$149"],
        "band_usd": [TIER_A_LOW, MODAL_LOW],
        "entry_usd": 39,
        "entry_reason": (
            "A tool/plumbing listing for the EA author (ICP C): the governance chassis and the "
            "one-command verification report. It is not a signal and carries no track record, so "
            "it enters at the Tier A floor, $39, the lowest paid point above the $30 minimum "
            "price, and earns up as its review base builds."
        ),
        "moves_it_up": (
            "Review count among EA authors. It is the credibility layer that a later product "
            "listing would lean on, so its floor price is a deliberate acquisition point."
        ),
        "ladder": [
            {"rule": "enter", "price_usd": 39},
            {"rule": "review base reaches the low tens", "price_usd": 49},
            {"rule": "review base reaches the mid tens", "price_usd": 99},
        ],
    },
]

# Candidate prices at which the commission maths is shown.
CANDIDATE_PRICES = (30.0, 39.0, 49.0, 79.0, 99.0, 100.0, 149.0, 347.0)


def build_record() -> Dict[str, object]:
    """The full M6 record: the band, the commission maths, and one price per product."""
    return {
        "id": "M6",
        "kind": "pricing",
        "wave": "WAVE_MARKET",
        "unit": "M6",
        "title": "The pricing decision, read off the live band",
        "interpreter": "/usr/bin/python3 (3.9.6)",
        "owns": [
            "docs/PRICING_DECISION.md",
            "tools/pricing_model.py",
            "out/wave_market/M6.json",
        ],
        "principle": (
            "Price from the CATEGORY BAND the live listings establish, never from effort. "
            "The buyer compares within a category, not against our commit count."
        ),
        "band": {
            "tier": "A -- volume utilities",
            "range_usd": [TIER_A_LOW, TIER_A_HIGH],
            "modal_usd": [MODAL_LOW, MODAL_HIGH],
            "cleared_floor_usd": CLEARED_FLOOR,
            "minimum_paid_price_usd": MARKET_FLOOR,
            "anchors": list(ANCHORS),
            "tier_b_note": (
                "Tier B enforcement guards run $59-$950 with a maximum of ~35 demo downloads; "
                "its two most expensive entries ($700, $950) have zero reviews -- asking prices, "
                "not cleared ones. Not an entry band."
            ),
        },
        "zero_review_rule": (
            "A new listing has ZERO reviews. It cannot price at the top of the band on day one, "
            "because the top of the band is what the TOP-REVIEWED listings clear at. Every entry "
            "below is under the $99-$100 modal; the modal is earned toward, not opened at."
        ),
        "commission": {
            "rate": COMMISSION_RATE,
            "charged_on": "each sale (MQL5 Market rules, section VII.4)",
            "minimum_price_of_paid_product_usd": MARKET_FLOOR,
            "correction": (
                "The '$30 minimum' in the brief is rule IV.13 -- the minimum PRICE of a paid "
                "product -- NOT a minimum commission. The commission is a flat 20%, so $100 nets "
                "$80, exactly as the brief states (100 -> 80). A 'max(20%, $30)' reading would "
                "give $70 at $100 and is wrong."
            ),
            "free_option": "a product may also be distributed at no cost (rule IV.12)",
        },
        "commission_table": [commission_row(p) for p in CANDIDATE_PRICES],
        "products": PRODUCTS,
        "no_commercial_claim": (
            "No customers, subscribers, revenue or AUM is claimed; a competitor's review count "
            "measures THEIR market, never our sales. The band is a pricing input, never a "
            "revenue forecast."
        ),
        "new_figures": [
            {
                "figure": "20% flat commission; $30 minimum PRICE of a paid product",
                "source": "https://www.mql5.com/en/market/rules (sections VII.4 and IV.13), re-verified live",
                "why": "the brief gives 20% and '$30 minimum'; the rules page shows the $30 is a minimum PRICE, not a minimum fee",
            },
            {
                "figure": "the entry prices $49 / $39 / $79 / $39 and the ladder rungs",
                "source": "this unit's decision, read off the measured band above",
                "why": "one price per product, each below the $99-$100 modal because a new listing has zero reviews",
            },
        ],
        "evidence_commands": [
            "/usr/bin/python3 tools/pricing_model.py            # prints + writes out/wave_market/M6.json",
            "/usr/bin/python3 -m pytest -p no:cacheprovider     # the mandatory green bar",
        ],
        "suite": {
            "command": "cd ~/knowledge/mql5-bots && /usr/bin/python3 -m pytest -p no:cacheprovider",
            "note": "the mandatory green bar; this unit re-ran it",
        },
    }


def render_text(record: Dict[str, object]) -> str:
    """A plain-text rendering of the decision, for the terminal."""
    lines = ["WAVE_MARKET M6 -- the pricing decision", ""]
    band = record["band"]
    lines.append("band: Tier A %s-$%s, modal $%s-$%s, cleared floor $%s"
                 % (band["range_usd"][0], band["range_usd"][1],
                    band["modal_usd"][0], band["modal_usd"][1], band["cleared_floor_usd"]))
    lines.append("")
    lines.append("one price per product (each below the $99-$100 modal -- zero reviews):")
    for p in PRODUCTS:
        lines.append("  %-58s $%s   (band $%s-$%s)"
                     % (p["name"], p["entry_usd"], p["band_usd"][0], p["band_usd"][1]))
    lines.append("")
    lines.append("commission (flat 20%, rule VII.4; $30 is a minimum PRICE, rule IV.13):")
    for row in record["commission_table"]:
        lines.append("  $%-7s -> fee $%-7s -> net $%s"
                     % (row["price_usd"], row["commission_usd"], row["net_usd"]))
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true",
                        help="print the record as JSON instead of the summary")
    parser.add_argument("--out", default=OUT_PATH,
                        help="where to write the record (default: out/wave_market/M6.json)")
    args = parser.parse_args()

    record = build_record()

    if args.json:
        print(json.dumps(record, indent=2, sort_keys=False))
    else:
        print(render_text(record))

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(record, fh, indent=2, sort_keys=False)
        fh.write("\n")
    print("\nwrote %s" % args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
