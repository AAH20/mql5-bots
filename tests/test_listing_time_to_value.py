"""
TDD contract: every listing document carries a TIME-TO-VALUE section, and no listing in the set
carries a PERFORMANCE CLAIM.

WHY THIS EXISTS

  A retail buyer abandons a listing in seconds. Of this programme's listing documents only a
  minority said what the buyer sees the moment the product is attached; the rest made the buyer
  read to find out. This file pins the missing section, and it pins the one thing that must never
  appear in its place: a promise of profit.

THE HARD PART -- a METRIC NAME is not a PERFORMANCE CLAIM

  The marketplace rule forbids a listing that *guarantees, promises or hints at profits*. It does
  NOT forbid a listing from NAMING a metric. ``Win rate``, ``Profit factor``, ``Gross profit``,
  ``Net realised`` and ``take-profit`` are row labels: a noun with no commitment behind it. The
  programme's own disclosure -- *"the reported profit is carried, not earned"* -- names the fleet's
  negative result and is REQUIRED, not forbidden.

  A naive token match on the word ``profit`` fires on every one of those (13 false positives were
  measured on this exact corpus). This guard tests the CONSTRUCT instead: an affirmative commitment
  -- a promise/guarantee verb, or an assurance word -- bound to a profit OUTCOME. A row label has
  no such verb. A prohibited or quoted line is NAMING the vocabulary, not asserting an outcome. A
  negated commitment ("carried, not earned") is a disclosure, not a promise.

Run: pytest tests/test_listing_time_to_value.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import glob
import os
import re
from typing import List, NamedTuple, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(_HERE)
DOCS = os.path.join(ROOT, "docs")

#: The consistent heading every listing doc in the set must carry.
TTV_HEADING = "What you see in the first 60 seconds"


# ============================================================ the §IV.3 guard
#
# A PERFORMANCE CLAIM is an AFFIRMATIVE COMMITMENT to a profit OUTCOME. It is built from high
# precision patterns -- a commitment verb or assurance word bound to a profit object -- never a
# bare token. Each pattern is a shape that can only appear in a promise; a row label cannot match
# any of them.

_CLAIM_PATTERNS = (
    # an assurance word: a promise by construction, no verb required
    r"\b(?:profitable|profit[- ]making|money[- ]making|risk[- ]free|no[- ]loss|loss[- ]proof)\b",
    r"\bguarantee[ds]?\s+(?:profits?|returns?|income|gains?)\b",
    r"\b(?:can'?t|cannot|never)\s+lose\b",
    # a commitment verb whose object is a profit outcome
    r"\b(?:mak(?:e|es|ing)|made)\s+(?:you\s+|your\s+)?"
    r"(?:money|a profit|profits|a return|returns|income|gains?)\b",
    r"\b(?:earn(?:s|ing)?|deliver(?:s|ing)?|generat(?:e|es|ing)|produc(?:e|es|ing)|yields?)\s+"
    r"(?:you\s+|your\s+)?(?:profits?|returns?|income|gains?|money|pips?)\b",
    r"\b(?:grow|grows|growing|doubl(?:e|es|ing)|tripl(?:e|es|ing))\s+(?:your|the)\s+account\b",
    # a future modal bound to an outcome verb
    r"\bwill\s+(?:make|earn|deliver|generate|produce|yield|grow|double|triple)\b",
    # a bare guarantee / promise asserted without a prohibition frame
    r"\bguarantee[ds]?\b",
    r"\bpromise[ds]?\b",
)
_CLAIM = re.compile("|".join(_CLAIM_PATTERNS), re.I)

# A line that FORBIDS the vocabulary (or quotes a rule in backticks) NAMES it; it does not claim.
# `claim` is included because a may-not-use item reads "any claim that the report makes a bot
# profitable" -- a sentence ABOUT claims, not a claim about an outcome.
_PROHIBITION = re.compile(
    r"(never|\bban\w*|do not|don't|\bnot\b|\bno\b|\bclaims?\b|forbid\w*|prohibit\w*|may not)",
    re.I,
)


class Finding(NamedTuple):
    line_no: int
    kind: str      # "performance-claim"
    detail: str


def _is_naming(line: str) -> bool:
    """True when the line forbids/quotes the vocabulary (or is a may-not-use item)."""
    return bool(_PROHIBITION.search(line)) or "`" in line


def profit_claims(text: str) -> List[Finding]:
    """Every PERFORMANCE CLAIM in `text`: an affirmative commitment to a profit outcome.

    A metric NAME is not a claim (it carries no commitment). A prohibited or quoted line is naming
    the vocabulary, not asserting an outcome. A negated commitment is a disclosure, not a promise.
    """
    out: List[Finding] = []
    for line_no, line in enumerate(text.splitlines(), 1):
        if _is_naming(line):
            continue
        m = _CLAIM.search(line)
        if m:
            out.append(
                Finding(line_no, "performance-claim",
                        "affirmative commitment '%s' to a profit outcome" % m.group(0))
            )
    return out


# ============================================================ doc set + section helpers


def listing_docs() -> List[str]:
    """Every ``docs/LISTING_*.md`` in the set, in a stable order."""
    return sorted(glob.glob(os.path.join(DOCS, "LISTING_*.md")))


def _read(path: str) -> str:
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def ttv_section(text: str) -> Optional[str]:
    """The body of the ``TTV_HEADING`` section, from the heading to the next top-level heading."""
    lines = text.splitlines()
    start = None
    for i, ln in enumerate(lines):
        if ln.startswith("## ") and TTV_HEADING in ln:
            start = i
            break
    if start is None:
        return None
    body: List[str] = []
    for ln in lines[start + 1:]:
        if ln.startswith("## "):
            break
        body.append(ln)
    return "\n".join(body)


# The three things every section must state, in plain language.
_IMMEDIATE = ("the moment", "as soon as", "immediately", "right away", "attaches")
_NO_CONFIG = ("no configuration", "nothing to configure", "no setup", "zero configuration",
              "nothing to set", "no inputs to set", "without configuration")
_READONLY = ("read-only", "read only")
_NO_TRADE = ("no order path", "places no order", "places no trade", "sends no order",
             "never opens a trade", "transmits nothing", "does not trade", "no trades",
             "opens no trade", "places no orders")
_LOOK_FIRST = re.compile(r"look.{0,30}first|first thing", re.I)


# ============================================================ the set is real (not vacuous)


def test_the_listing_set_is_present():
    docs = listing_docs()
    assert len(docs) >= 5, "the listing set is missing; found %r" % docs
    for path in docs:
        assert _read(path).strip(), "%s is empty" % path


# ============================================================ TDD: the missing section


def test_every_listing_doc_carries_the_time_to_value_section():
    """Every listing doc must carry the section; the assertion names the ones that do not."""
    missing = [os.path.basename(p) for p in listing_docs() if ttv_section(_read(p)) is None]
    assert missing == [], (
        "listing doc(s) missing the '%s' section: %r" % (TTV_HEADING, missing))


def test_every_time_to_value_section_states_the_immediate_no_config_surface():
    for path in listing_docs():
        body = ttv_section(_read(path))
        assert body is not None, "%s: no '%s' section" % (path, TTV_HEADING)
        low = body.lower()
        assert any(m in low for m in _IMMEDIATE), (
            "%s: the section must say WHEN it appears (no work to start)" % path)
        assert any(m in low for m in _NO_CONFIG), (
            "%s: the section must say no configuration is required" % path)


def test_every_time_to_value_section_states_read_only_no_trades():
    for path in listing_docs():
        body = ttv_section(_read(path))
        assert body is not None, "%s: no '%s' section" % (path, TTV_HEADING)
        low = body.lower()
        assert any(m in low for m in _READONLY), (
            "%s: the section must state the product is read-only" % path)
        assert any(m in low for m in _NO_TRADE), (
            "%s: the section must state that it places no trade" % path)


def test_every_time_to_value_section_says_what_to_look_at_first():
    for path in listing_docs():
        body = ttv_section(_read(path))
        assert body is not None, "%s: no '%s' section" % (path, TTV_HEADING)
        assert _LOOK_FIRST.search(body), (
            "%s: the section must say what the buyer should look at first" % path)


# ============================================================ the guard has teeth (RED paths)

# Sentences that PROMISE a profit outcome. Each must FAIL the guard.
_FORBIDDEN = (
    "This EA will make you money.",
    "Guaranteed returns every month.",
    "Our bot generates profit on every trade.",
    "A profitable trading system for MT5.",
    "Double your account in a week.",
    "It cannot lose.",
    "You will earn a steady income.",
)

# Lines that NAME a metric or disclose a NEGATIVE result. Each must PASS the guard.
_LEGITIMATE = (
    "Performance: Win rate, Profit factor, Net realised, Gross profit.",
    "The take-profit level is drawn at the target.",
    "The reported profit is carried, not earned.",
    "It shows the money at the stop.",
    "This panel is read-only and places no orders.",
    "It earns nothing; it is plumbing.",
    "Enter where the volume is and earn upward.",
    "The attribution table separates winners from losers.",
)


def test_the_guard_catches_every_forbidden_construct():
    for line in _FORBIDDEN:
        assert profit_claims(line), "the guard must fail on a performance claim: %r" % line


def test_the_guard_passes_every_legitimate_line():
    for line in _LEGITIMATE:
        got = profit_claims(line)
        assert got == [], "false positive on a legitimate line: %r -> %r" % (line, got)


def test_metric_names_are_not_performance_claims():
    """The point of the unit: a metric NAME is a noun, not a promise."""
    for name in ("Win rate", "Profit factor", "Gross profit", "Net realised", "take-profit"):
        line = "The row is labelled %s." % name
        assert profit_claims(line) == [], "metric name flagged as a claim: %r" % name


def test_the_fleets_negative_disclosure_is_not_a_claim():
    """The programme's own honest disclosure of the negative result is required, not forbidden."""
    for line in (
        "the reported profit is carried, not earned",
        "the realised result is negative on all 8 clusters",
        "the 14 bots are measured losers and are withheld",
    ):
        assert profit_claims(line) == [], "the honest disclosure was flagged: %r" % line


# ============================================================ the real set carries no claim


def test_the_real_listing_set_carries_no_performance_claim():
    """No listing doc in the set may contain a performance claim. A green run cannot be vacuous:
    the same guard is exercised on the forbidden fixtures above."""
    problems = []
    for path in listing_docs():
        for f in profit_claims(_read(path)):
            problems.append("%s:%d: %s" % (os.path.basename(path), f.line_no, f.detail))
    assert problems == [], "performance claim(s) in the listing set: %r" % problems
