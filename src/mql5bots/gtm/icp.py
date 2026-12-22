"""Ideal Customer Profile (ICP) registry, attraction index and product ladder.

All commercial figures are ILLUSTRATIVE planning values, not verified sales,
pricing or demand. The prices below are the on-disk list prices of the four
panel bundles (each dist/<Panel>/listing.txt), not a measured price response.
"""
from __future__ import annotations

from typing import Any, Dict, List

# The on-disk product ladder: four panel bundles and their published list prices.
PRODUCTS: List[Dict[str, Any]] = [
    {
        "id": "Panel_Journal",
        "name": "MT5 Read Only Trade Journal Panel",
        "price_usd": 39,
        "category": "Market > MetaTrader 5 > Utilities > Analyzers",
        "job": "Trade journal over the account's own closed deals: four pages of eight rows",
    },
    {
        "id": "Panel_Risk",
        "name": "MT5 Read Only Risk Panel with Live Loss",
        "price_usd": 49,
        "category": "Market > MetaTrader 5 > Utilities > Risk management",
        "job": "Six risk rows: risk amount, position size, exposure, margin estimate, "
               "money at stop, live unrealised result named LOSS when it is a loss",
    },
    {
        "id": "Panel_Enforcement",
        "name": "MT5 Read Only Enforcement Record Panel",
        "price_usd": 59,
        "category": "Market > MetaTrader 5 > Utilities > Risk management",
        "job": "Draws a sealed enforcement record: refusals, the rule each names, the "
               "gate's own reason string and the record identity",
    },
    {
        "id": "Panel_News",
        "name": "MT5 Read Only News Blackout Panel",
        "price_usd": 79,
        "category": "Market > MetaTrader 5 > Utilities > Informers",
        "job": "News-window state from the terminal's economic calendar: blackout, "
               "when it lifts and which currencies hold it",
    },
]

PRODUCT_IDS = [p["id"] for p in PRODUCTS]

MARKET_COMMISSION_RATE = 0.20   # Rules of Using the Market Service, VII.4
MARKET_MIN_PRICE_USD = 30       # MetaTrader 5 Help, How to Become a Seller

# Attraction index weights. Each ICP scores each factor 0-10; the weighted sum
# divided by 10 gives a 0-100 index. Weights sum to 100.
ATTRACTION_WEIGHTS: Dict[str, int] = {
    "pain": 20,            # how sharp the pain is today
    "reach": 20,           # reachable via MQL5 Market search keywords + terminal showcase
    "fit": 15,             # the panel genuinely solves it (read-only, no promises)
    "urgency": 15,         # a trigger forces a decision soon
    "price_headroom": 15,  # can pay the $39-$79 list price without friction
    "audience": 15,        # one buyer pulls others (educator, vendor, partner)
}

ICPS: List[Dict[str, Any]] = [
    {
        "id": "ICP-01",
        "name": "Journal-less discretionary trader",
        "segment": "retail_discretionary",
        "who": "Manual MT5 trader (one account, discretionary) who keeps results in a "
               "spreadsheet or not at all",
        "products": ["Panel_Journal"],
        "pain": "No record of the account's own closed deals: win rate, expectancy, "
                "drawdown streaks",
        "triggers": ["a losing month with no record to review",
                     "starting a trading plan or journal habit",
                     "a challenge or tax-season review"],
        "channels": ["MQL5 Market search: journal", "MQL5 blog / CodeBase article",
                     "WhatsApp and Facebook trading groups (MENA)"],
        "market_keywords": ["trade journal", "win rate", "profit factor", "expectancy",
                            "drawdown", "deal history"],
        "entry_offer": "Free Strategy-Tester trial; Panel_Journal at $39 for unlimited use",
        "proof": ["dist/Panel_Journal/screenshots/screenshot_1.png (real MT5 chart; rows NOT MEASURED)",
                  "dist/Panel_Journal/listing.txt"],
        "price_anchor_usd": 39,
        "cycle_days_illustrative": 7,
        "disqualifiers": ["wants signals or EA recommendations", "trades on MT4 only",
                          "wants the panel to place orders"],
        "attraction": {"pain": 9, "reach": 8, "fit": 9, "urgency": 6,
                       "price_headroom": 9, "audience": 5},
    },
    {
        "id": "ICP-02",
        "name": "Prop-firm challenge trader (risk-capped)",
        "segment": "prop_challenge",
        "who": "Trader on a prop-firm evaluation or funded account with daily-loss and "
               "max-drawdown caps",
        "products": ["Panel_Risk"],
        "pain": "Cannot see risk amount, position size, exposure, margin estimate and "
                "money at stop; oversizing ends challenges",
        "triggers": ["a failed challenge after an oversized lot", "a new challenge or account reset",
                     "a stop-out larger than planned"],
        "channels": ["MQL5 Market search: risk panel / position size",
                     "prop-firm community channels", "broker channel (12 squads)"],
        "market_keywords": ["risk management", "position size", "money at stop", "exposure",
                            "margin estimate", "risk panel"],
        "entry_offer": "Free Strategy-Tester trial; Panel_Risk at $49; names the losing state LOSS",
        "proof": ["dist/Panel_Risk/assets/screenshot_1.png (six rows; NOT MEASURED where uncomputable)",
                  "dist/Panel_Risk/listing.txt"],
        "price_anchor_usd": 49,
        "cycle_days_illustrative": 5,
        "disqualifiers": ["wants an auto-close or trade manager (the panel is read-only)",
                          "wants a profit forecast"],
        "attraction": {"pain": 10, "reach": 8, "fit": 9, "urgency": 8,
                       "price_headroom": 9, "audience": 5},
    },
    {
        "id": "ICP-03",
        "name": "News-window-averse systematic trader",
        "segment": "systematic_news",
        "who": "EA user or systematic trader whose plan says no trading around "
               "high-importance economic events",
        "products": ["Panel_News"],
        "pain": "No in-terminal view of the economic-calendar blackout window, when it "
                "lifts or which currencies hold it",
        "triggers": ["a stop-out around NFP or CPI", "a rule that says 'no trading around news'",
                     "a new calendar-driven strategy"],
        "channels": ["MQL5 Market search: news calendar / blackout", "MQL5 blog",
                     "systematic-trading communities"],
        "market_keywords": ["news blackout", "economic calendar", "high-importance news",
                            "calendar filter"],
        "entry_offer": "Free Strategy-Tester trial; Panel_News at $79 for unlimited use",
        "proof": ["dist/Panel_News/screenshots/screenshot_1.png (CLEAR state)",
                  "dist/Panel_News/listing.txt"],
        "price_anchor_usd": 79,
        "cycle_days_illustrative": 9,
        "disqualifiers": ["wants an EA news filter that blocks orders (the panel is read-only)"],
        "attraction": {"pain": 8, "reach": 7, "fit": 8, "urgency": 6,
                       "price_headroom": 7, "audience": 5},
    },
    {
        "id": "ICP-04",
        "name": "Signal seller / EA vendor who must show refusals",
        "segment": "vendor_evidence",
        "who": "MQL5 signal provider, EA seller or trading-room operator answering "
               "'why was there no trade?'",
        "products": ["Panel_Enforcement"],
        "pain": "No on-chart record of refusals: the rule, the gate's own reason string "
                "and the record identity",
        "triggers": ["a buyer asking why no trade during a drawdown",
                     "a pre-sale due-diligence question", "a post-incident review"],
        "channels": ["MQL5 blog / CodeBase article",
                     "MQL5 Market search: enforcement / audit record", "broker channel"],
        "market_keywords": ["enforcement record", "audit trail", "trading refusals",
                            "seal", "hash chain"],
        "entry_offer": "Free Strategy-Tester trial; Panel_Enforcement at $59 for unlimited use",
        "proof": ["dist/Panel_Enforcement/screenshots/screenshot_1.png (refusals, reasons, chain head, seal)",
                  "docs/ENFORCEMENT_RECORD.md"],
        "price_anchor_usd": 59,
        "cycle_days_illustrative": 14,
        "disqualifiers": ["wants a certification or regulator attestation",
                          "wants the panel to verify the seal itself (it shows the verify line only)"],
        "attraction": {"pain": 8, "reach": 6, "fit": 8, "urgency": 6,
                       "price_headroom": 8, "audience": 8},
    },
    {
        "id": "ICP-05",
        "name": "Trading educator / coach / community owner",
        "segment": "educator",
        "who": "Mentor or community owner who reviews students' trades and enforces a risk rule",
        "products": ["Panel_Journal", "Panel_Risk"],
        "pain": "Students arrive with no recorded numbers and oversize; the coach has no "
                "read-only chart window to point at",
        "triggers": ["a new cohort intake", "a student blowing an account",
                     "a 'journal every trade' rule not followed"],
        "channels": ["educator referrals (Market licence is per buyer)",
                     "WhatsApp and Facebook (MENA)", "broker channel"],
        "market_keywords": ["trade journal", "risk panel", "accountability"],
        "entry_offer": "Panel_Journal $39 + Panel_Risk $49 = $88; no group licence exists",
        "proof": ["the two panel screenshots", "dist/Panel_Journal, dist/Panel_Risk bundles"],
        "price_anchor_usd": 88,
        "cycle_days_illustrative": 21,
        "disqualifiers": ["wants a private licence key or white label (Market licences are per buyer)"],
        "attraction": {"pain": 7, "reach": 5, "fit": 8, "urgency": 5,
                       "price_headroom": 8, "audience": 10},
    },
    {
        "id": "ICP-06",
        "name": "MT5 utility collector / panel power-user",
        "segment": "utility_collector",
        "who": "Trader who already buys Market utilities and keeps several panels on one chart",
        "products": ["Panel_Journal", "Panel_Risk", "Panel_Enforcement", "Panel_News"],
        "pain": "Wants a complete read-only read-out set: journal, risk, news and enforcement",
        "triggers": ["browsing the Market new-products feed",
                     "finding one panel and looking for the rest",
                     "a price change on a watched utility"],
        "channels": ["MQL5 Market search and the seller's other products",
                     "terminal showcase"],
        "market_keywords": ["MT5 panel", "chart panel", "utility panel", "account panel"],
        "entry_offer": "Start at Panel_Journal $39; all four = $226",
        "proof": ["the four screenshots"],
        "price_anchor_usd": 226,
        "cycle_days_illustrative": 3,
        "disqualifiers": ["wants one all-in-one panel"],
        "attraction": {"pain": 5, "reach": 7, "fit": 7, "urgency": 4,
                       "price_headroom": 8, "audience": 3},
    },
    {
        "id": "ICP-07",
        "name": "Small prop desk / funded-account operator",
        "segment": "prop_desk",
        "who": "Small funded-account operation that needs a visible risk and refusal "
               "read-out for its traders",
        "products": ["Panel_Risk", "Panel_Enforcement"],
        "pain": "No daily risk numbers per trader and no refusal record the desk can point to",
        "triggers": ["a new desk policy on maximum exposure", "a trader breach review",
                     "a risk-audit request"],
        "channels": ["broker channel (12 squads / 330 agent slots)", "prop networks",
                     "direct channel"],
        "market_keywords": ["risk panel", "enforcement record", "trading desk"],
        "entry_offer": "Direct-channel conversation; a Market licence is per buyer",
        "proof": ["read-only posture: no order path", "two panel screenshots"],
        "price_anchor_usd": 59,
        "cycle_days_illustrative": 30,
        "disqualifiers": ["wants an order-blocking engine (out of scope of the listed panel)"],
        "attraction": {"pain": 8, "reach": 5, "fit": 7, "urgency": 6,
                       "price_headroom": 7, "audience": 7},
    },
    {
        "id": "ICP-08",
        "name": "Broker or academy distribution partner",
        "segment": "broker_partner",
        "who": "Broker or trading academy that wants to hand its traders a read-only risk "
               "and journal panel",
        "products": ["Panel_Journal", "Panel_Risk", "Panel_Enforcement", "Panel_News"],
        "pain": "Wants a client engagement and retention tool without building one",
        "triggers": ["a client-retention initiative", "a new academy intake",
                     "a partnership review"],
        "channels": ["broker channel (12 squads / 330 agent slots)", "WhatsApp (MENA)"],
        "market_keywords": ["client retention", "broker partner", "academy"],
        "entry_offer": "Direct-channel distribution conversation; no Market listing links (rule IV.10)",
        "proof": ["read-only posture; evidence boundary"],
        "price_anchor_usd": 226,
        "cycle_days_illustrative": 60,
        "disqualifiers": ["wants us to run a signal or manage money", "wants exclusivity"],
        "attraction": {"pain": 6, "reach": 4, "fit": 6, "urgency": 4,
                       "price_headroom": 8, "audience": 9},
    },
]

ICP_BY_ID = {i["id"]: i for i in ICPS}
PRODUCT_BY_ID = {p["id"]: p for p in PRODUCTS}


def product_by_id(product_id: str) -> Dict[str, Any]:
    """Return the product-ladder row for an id (KeyError when unknown)."""
    return PRODUCT_BY_ID[product_id]


def attraction_index(icp: Dict[str, Any]) -> Dict[str, Any]:
    """Attraction index 0-100 for one ICP with a transparent weighted breakdown."""
    a = icp["attraction"]
    breakdown = {k: round(w * int(a[k]) / 10.0, 1) for k, w in ATTRACTION_WEIGHTS.items()}
    total = sum(ATTRACTION_WEIGHTS[k] * int(a[k]) for k in ATTRACTION_WEIGHTS)
    score = int(round(total / 10.0))
    tier = "A" if score >= 75 else ("B" if score >= 55 else "C")
    return {
        "icp_id": icp["id"],
        "name": icp["name"],
        "score": score,
        "tier": tier,
        "breakdown": breakdown,
        "top_product": icp["products"][0],
    }


def rank_icps() -> List[Dict[str, Any]]:
    """Every ICP scored, highest attraction first (ties broken by id)."""
    scored = [attraction_index(icp) for icp in ICPS]
    scored.sort(key=lambda r: (-r["score"], r["icp_id"]))
    return scored
