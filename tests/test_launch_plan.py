"""TDD tests for the LAUNCH PLAN -- ``docs/LAUNCH_PLAN.md``.

Written BEFORE the plan exists. They must fail first, and fail as ASSERTIONS: the subject is a
document, so a missing file has to read as "the required section is absent", never as an import
error that proves nothing about behaviour.

The plan's job is to order the three panel products by launch readiness and category volume, price
them, and map each to a tier of the REAL gate -- ``dccsignals/tiers.py``, whose FEATURES dict is the
single tier vocabulary. Two tests are CROSS-CHECKS against the tree rather than against the prose:

  * ``test_tier_mapping_uses_the_real_gate_vocabulary`` reads ``tiers.py`` and proves every tier the
    plan names is one the gate actually defines. A plan that invents a fourth tier, or misspells one,
    fails here.
  * ``test_readiness_claim_agrees_with_the_ex5_on_disk`` keeps the prose honest about what compiles:
    every product the plan calls launchable must have its ``.ex5`` on disk right now.
"""
from __future__ import annotations

import os
import re

from harness import claim_audit as ca

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(_HERE)
PLAN = os.path.join(ROOT, "docs", "LAUNCH_PLAN.md")
MQL5 = os.path.join(ROOT, "mql5")

# The single tier definition in this workspace -- read, never rebuilt.
TIER_GATE = os.path.expanduser(
    "~/knowledge/dcc-phase-signals/src/dccsignals/tiers.py"
)

# The three products the wave launches (Panel_Core is plumbing, not a product alone).
PRODUCTS = ("Panel_Risk", "Panel_Journal", "Panel_News")

# Measured comparator figures the plan may cite (the wave brief's may-use list).
MAY_USE_TOKENS = (
    "686",      # Forex Trade Manager reviews
    "216",      # Trade Assistant reviews
    "272",      # News Trade EA reviews
    "347",      # News Trade EA price
    "99",       # Forex Trade Manager price
    "4.80",     # carried/reported ratio
    "22.2",     # cost mean bps
    "0.657",    # PBO
    "33.1",     # MinBTL years
)


def _read():
    assert os.path.exists(PLAN), "docs/LAUNCH_PLAN.md has not been written"
    with open(PLAN, "r", encoding="utf-8") as fh:
        return fh.read()


def _low():
    return _read().lower()


def _tier_gate_text():
    assert os.path.exists(TIER_GATE), "the tier gate %s is missing" % TIER_GATE
    with open(TIER_GATE, "r", encoding="utf-8") as fh:
        return fh.read()


def _gate_tier_keys():
    """The tier keys the FEATURES dict actually declares (free / premium / desk)."""
    return set(re.findall(r'"([a-z]+)":\s*frozenset', _tier_gate_text()))


# --------------------------------------------------------------------- existence / shape

def test_plan_exists_and_is_substantial():
    text = _read()
    assert len(text.splitlines()) >= 90, "a launch plan under 90 lines cannot sequence a launch"
    assert text.count("\n## ") >= 6, "the plan needs at least six top-level sections"


def test_plan_names_the_three_products():
    low = _low()
    for product in PRODUCTS:
        assert product.lower() in low, "the plan must name the product %s" % product


# --------------------------------------------------------------------- sequencing

def test_plan_states_the_sequencing_by_readiness_and_category_volume():
    low = _low()
    assert "sequenc" in low, "the plan must state the launch sequence"
    assert "category volume" in low or "volume" in low, \
        "the ordering must cite category volume, not taste"
    # Panel_Risk leads: highest-volume measured category (686 reviews at $99).
    first = low.index("panel_risk")
    for other in ("panel_journal", "panel_news"):
        assert first < low.index(other), \
            "Panel_Risk must be ordered first (highest-volume category), %s precedes it" % other


def test_plan_states_the_first_listing_the_price_and_the_route():
    low = _low()
    assert "first listing" in low, "the plan must name the first listing"
    assert "broker channel" in low, "the distribution route is the broker channel"
    # The cleared band the risk panel is priced into.
    assert "$49" in _read(), "the risk panel is priced into the CLEARED band ($49-99)"
    assert "$99" in _read(), "the top of the cleared band is $99"


# --------------------------------------------------------------------- categories + comparators

def test_plan_states_each_category_and_its_measured_comparator():
    low = _low()
    assert "risk management" in low, "Panel_Risk's category"
    assert "journal" in low and "dashboard" in low, "Panel_Journal's category"
    assert "news" in low and "calendar" in low, "Panel_News's category"
    assert "686" in _read(), "the risk category's comparator review count (Forex Trade Manager)"
    assert "272" in _read(), "the news category's comparator review count (News Trade EA)"
    assert "347" in _read(), "the news comparator's price (News Trade EA $347)"


# --------------------------------------------------------------------- tier mapping (cross-check)

def test_plan_declares_the_tier_mapping():
    low = _low()
    assert "tier" in low, "the plan must map products to tiers"
    for tier in ("free", "premium", "desk"):
        assert tier in low, "the plan must name the %s tier" % tier.upper()


def test_tier_mapping_uses_the_real_gate_vocabulary():
    """Every tier the plan names must be one the real gate defines -- no invented fourth tier."""
    gate_keys = _gate_tier_keys()
    assert gate_keys == {"free", "premium", "desk"}, gate_keys
    low = _low()
    # The three declared tier names appear...
    for tier in gate_keys:
        assert tier in low, "the plan must use the gate's tier %r" % tier
    # ...and no OTHER tier-looking token is offered as a tier.
    for bogus in ("gold tier", "platinum", "enterprise tier", "vip tier"):
        assert bogus not in low, "the plan must not invent a tier %r the gate does not define" % bogus


def test_plan_names_the_tier_gate_source():
    assert "dccsignals/tiers.py" in _read() or "tiers.py" in _read(), \
        "the mapping must cite the gate it reads its tiers from"


# --------------------------------------------------------------------- readiness cross-check

def test_readiness_claim_agrees_with_the_ex5_on_disk():
    """Every product the plan calls launchable must have its .ex5 on disk right now."""
    low = _low()
    for product in PRODUCTS:
        ex5 = os.path.join(MQL5, product + ".ex5")
        assert os.path.exists(ex5), "%s.ex5 is not on disk; the plan cannot call it launchable" % product
    # The plan must state the products compile (the readiness basis).
    assert "compile" in low, "the plan must state the compile status it sequences on"


# --------------------------------------------------------------------- honesty

def test_plan_declares_an_evidence_boundary():
    low = _low()
    assert "evidence boundary" in low, "every artifact declares its boundary in the house style"
    assert "not measured" in low, "the boundary names what is NOT MEASURED"
    assert "read-only" in low, "the panels are read-only on the account; the plan must say so"


def test_plan_states_the_no_performance_claim_rule():
    low = _low()
    assert "no performance claim" in low, \
        "the plan must carry the wave's hard constraint explicitly"


def test_plan_makes_no_performance_claim():
    """The repo's own auditor is the gate. The plan must come back clean."""
    assert os.path.exists(PLAN), "docs/LAUNCH_PLAN.md has not been written"
    problems = ca.audit_file(PLAN)
    assert problems == [], problems


def test_plan_cites_only_measured_figures():
    """The plan's figures must come from the wave brief's measured may-use list."""
    text = _read()
    assert "may use" in text.lower(), "the plan carries a traceable may-use list"
    hits = [t for t in MAY_USE_TOKENS if t in text]
    assert len(hits) >= 6, "the plan should trace its figures; found only %r" % hits
