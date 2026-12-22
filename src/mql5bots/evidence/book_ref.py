"""Citation registry for the two MetaQuotes reference books.

A design claim must trace to a page, not to a recollection. Each :class:`BookRef`
names the book (``doc``), the section ``heading``, the printed ``page``, and WHY that
page matters to this project (``why``).

``BookRef`` extends the frozen shared ``mql5bots.core.BookRef`` (doc, heading, page)
with ``why`` rather than redefining it, so a registry entry is still the same
provenance type ``Decision.book_ref`` expects, but now carries its own justification.
Only VERIFIED anchors belong in ``BOOK_REFS``: a heading/page pair taken from the
corpus, never reconstructed from memory.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple

from ..core import BookRef as _CoreBookRef
from ..core import ConfigError

#: The only two documents this project cites.
DOCS: Tuple[str, ...] = ("mql5", "nn")


@dataclass(frozen=True)
class BookRef(_CoreBookRef):
    """A provenance pointer that also states WHY the page is relevant.

    ``doc`` is restricted to ``DOCS`` and ``page`` must be positive, so a malformed
    citation fails at construction instead of silently pointing at nothing.
    """

    why: str

    def __post_init__(self) -> None:
        if self.doc not in DOCS:
            raise ConfigError(
                "book ref doc must be one of %s, got %r" % (", ".join(DOCS), self.doc))
        if self.page <= 0:
            raise ConfigError("book ref page must be positive, got %r" % (self.page,))
        if not self.why.strip():
            raise ConfigError(
                "book ref %s p%d states no reason" % (self.doc, self.page))


#: VERIFIED anchors. (doc, heading, page, why).
BOOK_REFS: List[BookRef] = [
    BookRef(
        "mql5",
        "6.4.7 Margin calculation for a future order: OrderCalcMargin",
        1178,
        "position sizing must be derived from the broker's OrderCalcMargin at the "
        "current price, not from a hard-coded lot constant"),
    BookRef(
        "mql5",
        "7.1.10 Application of graphic resources in trading",
        1616,
        "the on-chart panel with buttons is the supported way to expose live bot state "
        "and operator controls"),
    BookRef(
        "mql5",
        "6.2.1 Managing subscriptions to Depth of Market events",
        1136,
        "DOM events are broadcast-only and the MarketBook is unavailable in the strategy "
        "tester, so DOM-dependent logic cannot be a backtest assumption"),
    BookRef(
        "nn",
        "7.2 Developing an Expert Advisor template using MQL5",
        654,
        "the MetaQuotes EA template ships without a money management block, so position "
        "sizing must be added explicitly rather than inherited"),
]


def refs_for(doc: str) -> List[BookRef]:
    """Every registered citation in ``doc``. Rejects an unknown document name."""
    if doc not in DOCS:
        raise ConfigError(
            "unknown book ref doc %r; expected one of %s" % (doc, ", ".join(DOCS)))
    return [r for r in BOOK_REFS if r.doc == doc]


def find_ref(heading_substring: str) -> BookRef:
    """The first registered citation whose heading contains ``heading_substring``.

    Matching is case-insensitive and by substring, so a partial recollection can be
    resolved to the exact page. Raises ``LookupError`` when nothing matches.
    """
    needle = heading_substring.lower()
    for r in BOOK_REFS:
        if needle in r.heading.lower():
            return r
    raise LookupError(
        "no book ref heading contains %r" % (heading_substring,))
