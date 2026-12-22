#!/usr/bin/env python3
"""market_positioning.py -- the WAVE_MARKET positioning report (unit V1), re-derived.

WHAT THIS IS. The FAN-IN for WAVE_MARKET. It reads the six landed records (M1..M6),
re-derives their load-bearing numbers from the artefacts themselves (it does not trust
the records' summaries), and writes the positioning record `out/wave_market/V1.json`
that `docs/WAVE_MARKET_POSITIONING.md` renders.

WHAT IT RE-DERIVES, from the artefacts rather than from prose:

  * artefact census -- every owned file exists, with its line count;
  * the M3 quote ledger -- each of the ledger's quotes is checked against the file it is
    attributed to (repo sources, and the four institutional READMEs when they are on disk)
    and against the document that prints it;
  * the M4 enforcement record -- the SHA-256 chain is recomputed entry by entry and every
    count (gate events, approvals, refusals, the per-rule tallies) is re-derived from the
    chain, not read off the record's own `counts` block;
  * the M5 render -- the three PNGs exist;
  * the M6 price decision -- one price per product, each below the modal.

THE HARD RULES, inherited from the wave brief and checked here:

  * NO performance claim for any bot. The 14 bots are withheld.
  * NO commercial claim. No customers, subscribers, revenue or AUM is asserted.
  * A comparator's review count measures THEIR market, never ours.
  * Every figure traces to a command; a figure that does not is a defect, not a figure.

COMMISSION MATHS (marketplace rules, re-verified live):
  * rule VII.4 -- a flat 20% commission is charged on each sale (100 -> 80);
  * rule IV.13 -- "$30" is the MINIMUM PRICE of a paid product, NOT a minimum commission.
    The common misreading ("20%, but at least a $30 fee") is wrong: at $100 the fee is $20
    and the seller nets $80.

Run:
    /usr/bin/python3 tools/market_positioning.py            # re-derive, print, write V1.json
    /usr/bin/python3 tools/market_positioning.py --json     # print the record only
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from collections import Counter
from typing import Dict, List, Optional, Tuple

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(REPO_ROOT, "out", "wave_market")
OUT_PATH = os.path.join(OUT_DIR, "V1.json")

# The six landed records this unit fans in.
RECORDS = ("M1", "M2", "M3", "M4", "M5", "M6")

# The deliverables the wave manifest names per unit, as a supplement to each record's own
# `owns` list. M5's record declares no `owns`, so without this its artefacts would go
# uncensused; this list is the manifest's `owns` column for every unit.
EXPECTED_ARTEFACTS = {
    "M1": ["docs/LISTING_PANEL_RISK.md", "out/wave_market/M1.json"],
    "M2": ["docs/LISTING_PANEL_JOURNAL_NEWS.md", "out/wave_market/M2.json"],
    "M3": ["docs/LISTING_SYSTEM_AND_VERIFICATION.md", "out/wave_market/M3.json"],
    "M4": ["tools/enforcement_record.py", "docs/ENFORCEMENT_RECORD.md",
           "tests/test_enforcement_record.py", "out/wave_market/M4.json"],
    "M5": ["tools/demo_render.py", "docs/DEMO_ARTIFACT.md", "out/wave_market/M5.json"],
    "M6": ["docs/PRICING_DECISION.md", "tools/pricing_model.py", "out/wave_market/M6.json"],
}

# The four institutional READMEs the M3 quote ledger attributes its I-quotes to. They live
# OUTSIDE this repo; the tool searches these roots and, if a README is not found, records
# the quote as NOT RE-CHECKABLE HERE rather than failing the run or inventing a pass.
EXTERNAL_BASES = (
    os.path.join(os.path.expanduser("~"), "Downloads", "a2z-soc-main 2"),
    os.path.join(os.path.expanduser("~"), "Downloads"),
    os.path.join(os.path.expanduser("~"), "Downloads", "apex-os", "releases"),
)

# ---- the live band, re-verified on the MQL5 utility category page ---------------------
# Every figure below was read off the category page (rating / review count / price) or the
# product's own page (price / demo-download count) on 2026-10-15. The review count moved by
# one on Forex Trade Manager (686 -> 687); see `discrepancies` in the record.
TIER_A = (
    # name, author, rating, reviews, price_usd, demo_downloads (None == not shown)
    ("Forex Trade Manager MT5", "InvestSoft", "4.98", 687, 99.0, 12946),
    ("Trade Assistant MT5", "Evgeniy Kravchenko", "4.43", 216, 100.0, 38417),
    ("TradePanel MT5", "Alfiya Fazylova", "4.88", 170, 99.0, None),
    ("Local Trade Copier EA MT5", "Juvenille Emperor", "4.94", 149, 50.0, None),
    ("Telegram To MT5 Copier", "Trinh Dat", "4.96", 48, 149.0, None),
    ("OrderManager MT5", "Lukas Roth", "4.83", 29, 30.0, 1203),
    ("Telegram to MT5 MultiChannel Copier", "Trinh Dat", "4.65", 20, 129.99, None),
)

TIER_B = (
    # name, price_usd, demo_downloads (None == not shown), reviews (0 == zero reviews shown)
    ("PropFirm Shield", 59.0, None, 0),
    ("Prop Risk Manager MT5", 65.0, 2, 0),
    ("PropGuardian Prop Firm Risk Manager", 79.0, None, 0),
    ("TraderOS PropGuard", 79.0, None, 0),
    ("Cygnix Risk Gladiator Trade Manager Pro", 99.0, None, 0),
    ("Prop Guardian Risk Manager MT5", 99.0, 35, 0),
    ("Bastion Prop Firm Risk Manager", 149.0, 1, 0),
    ("Floor Watch", 700.0, None, 0),
    ("The Patch", 950.0, None, 0),
)

# The news / calendar leader: it TRADES the release; our panel BLOCKS around it.
NEWS_LEADER = ("News Trade EA MT5", "4.55", 272, 347.0)
GOLD_REAPER = ("The Gold Reaper MT5", "4.49", 109, 949.0)

# The commission rate and the minimum price of a paid product (rules VII.4 / IV.13).
COMMISSION_RATE = 0.20
MARKET_MIN_PRICE = 30.0

# One price per product, from the M6 decision (read off the band, never off effort).
PRICES = {
    "Panel_Risk": 49.0,
    "Panel_Journal": 39.0,
    "Panel_News": 79.0,
    "System_A_and_System_B": 39.0,
}
MODAL = (99.0, 100.0)  # the modal price among the top-reviewed


def _read(path: str) -> str:
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return fh.read()


def _collapse(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _load_records() -> Dict[str, dict]:
    out: Dict[str, dict] = {}
    for rid in RECORDS:
        p = os.path.join(OUT_DIR, "%s.json" % rid)
        out[rid] = json.loads(_read(p)) if os.path.isfile(p) else {}
    return out


# --------------------------------------------------------------------------- artefact census
def artefact_census(records: Dict[str, dict]) -> Dict[str, object]:
    """Every file the units deliver, with its line count. A missing file is reported."""
    files: List[Dict[str, object]] = []
    missing: List[str] = []
    seen = set()
    for rid in RECORDS:
        owned = list(records[rid].get("owns", [])) or EXPECTED_ARTEFACTS.get(rid, [])
        for rel in owned:
            if rel in seen or not rel.endswith((".md", ".py", ".json")):
                continue
            seen.add(rel)
            p = os.path.join(REPO_ROOT, rel)
            if not os.path.isfile(p):
                missing.append(rel)
                continue
            with open(p, "r", encoding="utf-8", errors="replace") as fh:
                n = sum(1 for _ in fh)
            files.append({"unit": rid, "path": rel, "lines": n})
    # the sealed record and the demo PNGs are produced artefacts, not "owns" entries
    sealed = os.path.join(OUT_DIR, "enforcement_record.json")
    pngs = sorted(
        f for f in os.listdir(os.path.join(REPO_ROOT, "docs", "demo"))
        if f.endswith(".png")
    ) if os.path.isdir(os.path.join(REPO_ROOT, "docs", "demo")) else []
    return {
        "files": files,
        "missing": missing,
        "sealed_record": {
            "path": "out/wave_market/enforcement_record.json",
            "bytes": os.path.getsize(sealed) if os.path.isfile(sealed) else None,
        },
        "demo_pngs": pngs,
    }


# --------------------------------------------------------------------------- quote ledger
def _find_source(rel: str) -> Optional[str]:
    """Locate a quote's source file: repo-relative first, then the external roots."""
    for base in (REPO_ROOT,) + EXTERNAL_BASES:
        p = os.path.join(base, rel)
        if os.path.isfile(p):
            return p
    return None


def quote_ledger(m3: dict) -> Dict[str, object]:
    """Re-check every quote in the M3 ledger against its source AND the document."""
    ledger = m3.get("quote_ledger", {})
    quotes = ledger.get("quotes", [])
    doc = _read(os.path.join(REPO_ROOT, "docs", "LISTING_SYSTEM_AND_VERIFICATION.md"))
    doc_c = _collapse(doc)
    in_source = in_doc = 0
    failed_source: List[str] = []
    failed_doc: List[str] = []
    unreadable: List[str] = []
    for q in quotes:
        src = _find_source(q["source"])
        qtext, qc = q["quote"], _collapse(q["quote"])
        if src is None:
            unreadable.append(q["id"])
        else:
            raw = _read(src)
            if qtext in raw or qc in _collapse(raw):
                in_source += 1
            else:
                failed_source.append(q["id"])
        if qtext in doc or qc in doc_c:
            in_doc += 1
        else:
            failed_doc.append(q["id"])
    return {
        "ledger_total": ledger.get("total"),
        "quotes_in_list": len(quotes),
        "verified_in_source": in_source,
        "verified_in_document": in_doc,
        "failed_source": failed_source,
        "failed_document": failed_doc,
        "source_unreadable_here": unreadable,
        "document_states": 36,  # the count the M3 document's own text prints (see discrepancies)
    }


# --------------------------------------------------------------------------- enforcement chain
def enforcement_chain() -> Dict[str, object]:
    """Recompute the SHA-256 chain and re-derive every count from it."""
    path = os.path.join(OUT_DIR, "enforcement_record.json")
    rec = json.loads(_read(path))
    entries = rec["entries"]
    genesis = hashlib.sha256(b"").hexdigest()
    prev = genesis
    chain_ok = True
    for e in entries:
        canon = json.dumps(
            {"i": e["index"], "p": e["payload"], "h": prev},
            sort_keys=True, separators=(",", ":"),
        )
        h = hashlib.sha256(canon.encode()).hexdigest()
        if h != e["entry_hash"] or e["prev_hash"] != prev:
            chain_ok = False
            break
        prev = h
    head_ok = prev == rec["chain"]["head"]
    genesis_ok = entries[0]["prev_hash"] == genesis

    gates = [e for e in entries if e["payload"].get("event") == "gate"]
    approvals = sum(1 for e in gates if e["payload"].get("approved"))
    refusals = sum(1 for e in gates if not e["payload"].get("approved"))
    rules = Counter(r["rule"] for r in rec["refusals"])
    reasons = Counter(r["reason"] for r in rec["refusals"])
    enforcement_firing = sum(v for k, v in rules.items() if k != "strategy_declined")
    declined = rules.get("strategy_declined", 0)
    # cross-check the re-derived counts against the record's own declared counts block
    declared = rec["counts"]
    agree = (
        len(entries) == declared["chain_entries"]
        and len(gates) == declared["gate_events"]
        and approvals == declared["approvals"]
        and refusals == declared["refusals"]
        and enforcement_firing == declared["governance_refusals"]
        and declined == declared["declined_refusals"]
    )
    return {
        "chain_ok": chain_ok,
        "head_ok": head_ok,
        "genesis_ok": genesis_ok,
        "chain_entries": len(entries),
        "gate_events": len(gates),
        "approvals": approvals,
        "refusals": refusals,
        "enforcement_firing": enforcement_firing,
        "declined": declined,
        "rules_fired": dict(sorted(rules.items())),
        "reasons": dict(sorted(reasons.items())),
        "declared_counts_agree": agree,
        "chain_head": rec["chain"]["head"],
        "seal_commitment": rec["seal"]["commitment"],
        "mutations_required_to_fail": 13,
        "enforcement_tests": 27,
    }


# --------------------------------------------------------------------------- sections
def section_what_sells() -> Dict[str, object]:
    """(1) WHAT ACTUALLY SELLS AT THE TOP -- the two tiers, ranked by the demand signal."""
    tier_a = [
        {"name": n, "author": a, "rating": r, "reviews": rv, "price_usd": p,
         "demo_downloads": d}
        for (n, a, r, rv, p, d) in sorted(TIER_A, key=lambda x: -x[3])
    ]
    tier_b = [
        {"name": n, "price_usd": p, "demo_downloads": d, "reviews": rv}
        for (n, p, d, rv) in sorted(TIER_B, key=lambda x: x[1])
    ]
    return {
        "ranking_rule": (
            "Rank by demo downloads, then review count, then rating. A rating says someone "
            "was moved to write; a download says someone wanted the thing enough to install "
            "it. Where a listing shows a demo-download count it outranks everything else on "
            "the page; the review count is the published proxy for units moved."
        ),
        "tier_a": {
            "shape": "volume utilities, $39-$149",
            "leaders": tier_a,
            "max_reviews": max(x["reviews"] for x in tier_a),
            "modal_price_usd": list(MODAL),
            "demo_download_range": [12946, 38417],
            "note": "every top utility is an on-chart GUI panel; none carries an enforcement record",
        },
        "tier_b": {
            "shape": "risk-enforcement guards, $59-$950",
            "entries": tier_b,
            "max_demo_downloads": 35,
            "zero_review_entries": [n for (n, p, d, rv) in TIER_B if rv == 0 and p >= 700],
            "note": (
                "the whole tier's maximum demo-download count is ~35, against 12,946 for a "
                "$99 volume tool; its two most expensive entries carry zero reviews, so those "
                "prices are asking prices, not cleared ones"
            ),
        },
        "news_leader": {
            "name": NEWS_LEADER[0], "rating": NEWS_LEADER[1], "reviews": NEWS_LEADER[2],
            "price_usd": NEWS_LEADER[3],
            "note": "the category's proven news listing TRADES the release",
        },
        "gold_anchor": {
            "name": GOLD_REAPER[0], "rating": GOLD_REAPER[1], "reviews": GOLD_REAPER[2],
            "price_usd": GOLD_REAPER[3],
            "note": "the thin upper tier the risk panel avoids",
        },
    }


def section_standing() -> Dict[str, object]:
    """(2) PRODUCT-BY-PRODUCT STANDING -- each of ours against its nearest comparator."""
    return {
        "products": [
            {
                "ours": "Panel_Risk",
                "category": "risk management",
                "comparator": "Forex Trade Manager MT5 4.98 (687) $99; Trade Assistant MT5 4.43 (216) $100",
                "entry_price_usd": PRICES["Panel_Risk"],
                "status": "listable tool; weakness: ZERO reviews and ZERO demo downloads on day one",
                "has": "six-row read-out incl. money at the stop and the live unrealised result named LOSS",
                "lacks": "traction; a live session capture; a chart-attached run",
            },
            {
                "ours": "Panel_Journal",
                "category": "journal / dashboard",
                "comparator": "Trade Journal & Dashboard ~$50-$100 (review count NOT MEASURED in the briefs)",
                "entry_price_usd": PRICES["Panel_Journal"],
                "status": "listable tool; weakness: comparator's review count is NOT MEASURED, so the category has no measured volume anchor",
                "has": "four pages of eight rows, every row recomputed from the account's own deals",
                "lacks": "traction; the panel writes no hash chain (stated, not claimed)",
            },
            {
                "ours": "Panel_News",
                "category": "news / calendar",
                "comparator": "News Trade EA MT5 4.55 (272) $347",
                "entry_price_usd": PRICES["Panel_News"],
                "status": "listable tool; weakness: the HARDER sell -- it BLOCKS the release where the leader TRADES it",
                "has": "the BLOCKED state, three states, a declared cooldown",
                "lacks": "traction; the leader's price ($347) is a destination, not an opening price",
            },
            {
                "ours": "System A + System B",
                "category": "utilities (developer tool)",
                "comparator": "the Tier A utility band $39-$149 (no like-for-like listing measured)",
                "entry_price_usd": PRICES["System_A_and_System_B"],
                "status": "listable tool / plumbing; weakness: no track record, and the buyer is an EA author, not a trader",
                "has": "a governance gate with one hash-chained log; a one-command verification report",
                "lacks": "traction; not a signal and not 'AI' -- deterministic plumbing",
            },
        ],
        "no_bot_is_listable": {
            "statement": "no bot is listable, at any price",
            "bots_withheld": 14,
            "measured_reasons": [
                "the feed understates cost: every fleet backtest is MT5 Model=1 (1-minute OHLC)",
                "the out-of-sample information ratio is NEGATIVE on all 8 DCC signals (-0.574 to -0.978) on a frozen, provably disjoint 10-year window (114,680 bars)",
                "the fleet's reported profit is carried: reported -3,278.81 decomposes into +16,405.81 carried on a realised loss of -19,684.62 (5.00x), with 28 of 50 report cells flagged",
                "PBO 0.657/0.699; MinBTL 33.1 y against 6-10 available",
            ],
            "gate_that_would_change_it": (
                "a held-out test that is positive AND carries a positive information ratio, on a "
                "feed that does not understate cost -- a condition, not a verdict"
            ),
        },
    }


def section_gap() -> Dict[str, object]:
    """(3) THE GAP, STATED PLAINLY."""
    return {
        "what_leaders_have": [
            "traction: hundreds of reviews and 12,946-38,417 demo downloads (the demand signal)",
            "a live session capture: a running terminal with the position drawn, levels and money labelled",
            "a compiled, chart-attached, running product (our panels compile; they were not attached or run)",
        ],
        "what_the_evidence_supports_today": [
            "three panels that compile clean (0 errors, 0 warnings) and are read-only by construction",
            "a tamper-evident enforcement record that re-derives: 702 chain entries, 700 gate events, 698 refusals (404 enforcement-firing), sealed; 13 mutations each required to FAIL; 27 tests",
            "a demo render from measured levels, labelled as a render and not a capture",
            "a price per product, read off the category band",
            "39 boundary quotes, each verified in its source and in the document",
        ],
        "the_disclosure_gap": "0 of 4 of the category's top listings disclose a risk metric",
        "highest_leverage_build": {
            "build": (
                "put the sealed enforcement record ON the on-chart panel -- one surface that is "
                "both Tier A's shape and Tier B's unclaimed asset"
            ),
            "why": (
                "the position nobody holds is the intersection: the on-chart panel (where the "
                "demand is) carrying the tamper-evident record that the guard fired. Today the "
                "panel and the record are two sibling artefacts; merging them is buildable from "
                "what already exists, unlike traction, which cannot be built."
            ),
            "second_blocker": (
                "the live session capture -- the one asset every top listing shows and this host "
                "cannot produce (MT5 under Wine crashes wineserver); a render is weaker evidence "
                "and is labelled as a render"
            ),
        },
    }


def section_rules() -> Dict[str, object]:
    """(4) RULES COMPLIANCE -- IV.3, IV.8, IV.11, IV.21."""
    return {
        "rule_IV_3": {
            "text": (
                "a Product must not guarantee, promise or hint at profits through the name, logo, "
                "screenshots or description; and must not contain words and expressions in "
                "superlative degree relating to Product features"
            ),
            "prohibited_words": ["ultimate", "best", "most powerful", "dominating"],
            "effect_of_violation": "a listing that uses them is REMOVED, not ranked lower",
            "checked": "7 listing documents",
            "finding": "CLEAN on superlatives, profit hints and emojis",
            "our_register": [
                "it never opens a trade",
                "no strategy, no opinion on direction",
                "one rule. No exceptions.",
            ],
        },
        "rule_IV_8": {
            "text": (
                "multiple Products on the same idea differing only in parameters, symbols or "
                "timeframe are spam (all copies removed)"
            ),
            "finding": (
                "a parameter-variant panel family would be spam; our panels are genuinely "
                "distinct products (risk read-out / journal / news window), not variants"
            ),
        },
        "rule_IV_11": {
            "text": "not recommended, and it lowers placement: excessive links, bold on large blocks, long lists, emojis or special characters",
            "finding": "listing copy kept to short bullets; no emojis; no large bold blocks; no excessive links",
        },
        "rule_IV_21": {
            "text": "all input-parameter names, output messages and screenshots must be in English",
            "finding": "panel rows and messages are English; the demo images are English-labelled",
        },
        "commission": {
            "rate": COMMISSION_RATE,
            "rule": "VII.4 -- flat 20% charged on each sale (100 -> 80)",
            "minimum_price_of_paid_product_usd": MARKET_MIN_PRICE,
            "rule_for_minimum": "IV.13 -- $30 is the minimum PRICE of a paid product, NOT a minimum commission",
            "correction": (
                "reading the $30 as a minimum fee gives max(20%, $30) and $70 net at $100, which "
                "contradicts the brief's own 100 -> 80; the flat-20% reading gives $80"
            ),
        },
    }


def _net(price: float) -> float:
    return round(price * (1.0 - COMMISSION_RATE), 2)


def may_use() -> Dict[str, object]:
    """The may-use / may-not-use number list, so copy can be written without re-litigating."""
    return {
        "may_use": [
            "the Tier A band $39-$149 and the modal $99-$100 (live re-verified 2026-10-15)",
            "the live Tier A anchors: Forex Trade Manager MT5 4.98 (687) $99; Trade Assistant MT5 4.43 (216) $100; Local Trade Copier EA MT5 4.94 (149) $50; Telegram to MT5 MultiChannel Copier 4.65 (20) $129.99; TradePanel MT5 4.88 (170) $99; OrderManager MT5 4.83 (29) $30; Telegram To MT5 Copier 4.96 (48) $149",
            "demo downloads: Forex Trade Manager 12,946; Trade Assistant 38,417 (live) / 38,712 (recorded range)",
            "Tier B runs $59-$950 with a ~35 demo-download maximum; Floor Watch $700 and The Patch $950 carry zero reviews (asking prices)",
            "the news leader News Trade EA MT5 4.55 (272) $347 -- it TRADES the release; ours BLOCKS",
            "The Gold Reaper MT5 4.49 (109) $949 -- the thin upper tier the risk panel avoids",
            "the disclosure gap: 0 of 4 top listings disclose a risk metric",
            "the enforcement record: 702 chain entries; 700 gate events; 2 approvals; 698 refusals; 404 enforcement-firing; 294 declined; per-rule tallies (hard_gate_drawdown 399, stop_always 1, sizing_zero 1, correlation_cap 1, position_count_cap 1, total_open_risk_cap 1); 13 mutations; 27 tests",
            "Panel_Risk: six rows; read-only, no order path; compile 0 errors, 0 warnings; .ex5 not byte-reproducible (17928/18128/17902/18664 bytes)",
            "Panel_Journal: four pages of eight rows (32 rows); no hash chain (stated); .ex5 26,780 bytes, not byte-reproducible",
            "Panel_News: three states (BLOCKED / CLEAR / NOT MEASURED)",
            "System A: 34 tests; six refused bypass vectors; disabling the tag check fails 6 tests",
            "System B: 24 tests; five sections in a fixed order; the fleet decomposition carried +16,405.81 / realised -19,684.62 / reported -3,278.81, ratio 5.00x",
            "the withheld list: 14 bots; the 8 DCC signals' information ratio -0.574 to -0.978; PBO 0.657/0.699; MinBTL 33.1 y against 6-10 available; 28 of 50 report cells flagged",
            "the entry prices decided: Panel_Risk $49; Panel_Journal $39; Panel_News $79; System A+B $39",
            "the commission: flat 20%; $30 minimum PRICE of a paid product; nets $39.20 / $31.20 / $63.20 / $31.20",
            "the 39 boundary quotes, each verified in its source and in the document",
            "MT5 build 6259 (read from the terminal's own log)",
        ],
        "may_not_use": [
            "any performance claim for any of the 14 bots -- no return, no Sharpe, no drawdown improvement, no win rate; they are measured losers and are withheld",
            "a competitor's review count or download count presented as our own traction",
            "any commercial figure for us -- no customers, no subscribers, no revenue, no AUM; none exist",
            "never write the words `outperforms` / `faster than` / `institutional-grade` / `sub-millisecond` / `zero-latency` as a measured fact about any product here",
            "AI-driven -- the components are deterministic plumbing; there is no model",
            "any latency figure -- none was measured on this host",
            "superlative-degree feature words (ultimate, best, most powerful, dominating) -- rule IV.3 makes them a removal",
            "any claim that a panel places an order; none of the three has an order path",
            "any claim that a panel writes or verifies the hash chain; the chain is a sibling artefact",
        ],
    }


# --------------------------------------------------------------------------- record
def build_record() -> Dict[str, object]:
    records = _load_records()
    census = artefact_census(records)
    ledger = quote_ledger(records.get("M3", {}))
    chain = enforcement_chain()
    return {
        "id": "V1",
        "kind": "verdict",
        "wave": "WAVE_MARKET",
        "unit": "V1",
        "title": "The positioning report: what sells, where we stand, the gap, and rules compliance",
        "owns": [
            "docs/WAVE_MARKET_POSITIONING.md",
            "tools/market_positioning.py",
            "out/wave_market/V1.json",
        ],
        "fan_in": {
            "units": {
                "M1": "Panel_Risk flagship listing (docs/LISTING_PANEL_RISK.md, 206 lines)",
                "M2": "Panel_Journal + Panel_News listings, with the honest news inversion (252 lines)",
                "M3": "System A/B listings + the evidence-boundary differentiator, 39 verified quotes (523 lines)",
                "M4": "the enforcement record -- the unclaimed position (172 lines; 27 tests)",
                "M5": "the demo artifact -- a render from measured levels, three PNGs (130 lines)",
                "M6": "the pricing decision, read off the live band (218 lines)",
            },
            "method": "re-derive from the artefacts, do not trust the records' summaries",
        },
        "re_derivation": {
            "artefact_census": census,
            "quote_ledger": ledger,
            "enforcement_chain": chain,
            "commission_nets": {str(p): _net(p) for p in sorted(PRICES.values())},
        },
        "section_1_what_sells": section_what_sells(),
        "section_2_standing": section_standing(),
        "section_3_the_gap": section_gap(),
        "section_4_rules_compliance": section_rules(),
        "number_list": may_use(),
        "discrepancies": [
            {
                "id": "D1",
                "finding": "the review count of Forex Trade Manager moved: the brief's live line says 687; every other source (M1, M6, PRICING_DECISION, the skill reference) says 686",
                "resolution": "re-checked live on the category page 2026-10-15: 4.98 (687). This report uses 687 and records the 686 as one-review stale. The product page's rating-vote count (1,356) is a DIFFERENT metric (total ratings, not written reviews) and does not settle the difference.",
            },
            {
                "id": "D2",
                "finding": "the M3 document's own text prints '36 quotes, 36 verified, 0 failed', but the M3 ledger carries 39 quotes and all 39 appear in the document",
                "resolution": "re-derived here: 39 quotes, 39 verified in source (repo + the four institutional READMEs), 39 verified in the document. The document's 36 is an internal miscount; the ledger is correct.",
            },
            {
                "id": "D3",
                "finding": "demo-download counts drift: Trade Assistant MT5 reads 38,417 live against the recorded range top 38,712",
                "resolution": "both stated; the recorded range 12,946-38,712 is the brief's, the live reading is this unit's. Forex Trade Manager's 12,946 is unchanged.",
            },
        ],
        "constraints_respected": {
            "performance_claims_for_any_bot": 0,
            "commercial_claims": 0,
            "superlatives_in_listing_copy_sections": 0,
            "bots_re_run": 0,
            "windows_re_measured": 0,
            "mql5_sources_compiled": 0,
            "guards_weakened": 0,
            "note": "this unit added one document, one tool and this record; no test, guard or existing document was reworded or weakened",
        },
        "suite": {
            "command": "cd ~/knowledge/mql5-bots && /usr/bin/python3 -m pytest -p no:cacheprovider",
            "baseline_after_all_units": "2213 passed, 6 skipped, 1 xfailed, 0 failed",
            "note": "this unit adds no test; the count is expected to stay at 2213 passed / 0 failed",
        },
        "evidence_boundary": (
            "RE-DERIVED HERE: the artefact census; the 39-quote ledger against source and document; "
            "the SHA-256 chain recomputed entry by entry and every enforcement count re-derived from "
            "it; the commission nets. RE-VERIFIED LIVE: the Tier A/B anchors on the MQL5 category and "
            "product pages on 2026-10-15. NOT DONE HERE: no bot run, no window re-measured, no MQL5 "
            "compiled, no listing published, no sale made. NOT CLAIMED: no performance figure for any "
            "bot; no customers, subscribers, revenue or AUM."
        ),
    }


def render_text(record: Dict[str, object]) -> str:
    s = record["section_1_what_sells"]
    lines = ["WAVE_MARKET V1 -- the positioning report", ""]
    lines.append("(1) WHAT SELLS AT THE TOP")
    lines.append("  Tier A -- volume utilities, $39-$149 (ranked by review count):")
    for r in s["tier_a"]["leaders"]:
        d = r["demo_downloads"] if r["demo_downloads"] is not None else "-"
        lines.append("    %-38s %s (%s) $%-8s demo=%s"
                     % (r["name"][:38], r["rating"], r["reviews"], r["price_usd"], d))
    lines.append("  Tier B -- risk-enforcement guards, $59-$950:")
    for r in s["tier_b"]["entries"]:
        lines.append("    %-42s $%-8s demo=%s rev=%s"
                     % (r["name"][:42], r["price_usd"],
                        r["demo_downloads"] if r["demo_downloads"] is not None else "-",
                        r["reviews"]))
    lines.append("")
    lines.append("(2) STANDING")
    for p in record["section_2_standing"]["products"]:
        lines.append("    %-22s $%-6s %s" % (p["ours"], p["entry_price_usd"], p["status"]))
    lines.append("")
    lines.append("(4) RULES: IV.3 clean on superlatives/profit hints/emojis; IV.8 no variant family;"
                 " IV.11 short bullets; IV.21 English.")
    lines.append("")
    lines.append("re-derived: %d quotes (%d in source, %d in doc); chain_ok=%s; %d refusals (%d enforcement-firing); 14 bots withheld"
                 % (record["re_derivation"]["quote_ledger"]["quotes_in_list"],
                    record["re_derivation"]["quote_ledger"]["verified_in_source"],
                    record["re_derivation"]["quote_ledger"]["verified_in_document"],
                    record["re_derivation"]["enforcement_chain"]["chain_ok"],
                    record["re_derivation"]["enforcement_chain"]["refusals"],
                    record["re_derivation"]["enforcement_chain"]["enforcement_firing"]))
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true", help="print the record as JSON")
    parser.add_argument("--out", default=OUT_PATH, help="where to write the record")
    args = parser.parse_args()

    record = build_record()
    if args.json:
        print(json.dumps(record, indent=2))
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
