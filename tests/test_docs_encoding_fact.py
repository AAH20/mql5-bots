"""Regression guard: the report-encoding fact must not silently vanish from the docs.

Why this exists. A bulk token replacement — run to clean up a correction — stripped the token
`UTF-16LE` from EVERY document that carried it, because the replacement was applied across
`docs/**` instead of to an explicit file list. There is no git tree in this repo, so there was no
diff and no restore: the loss could not even be enumerated.

The fact itself is load-bearing. MT5 Strategy Tester `.htm` reports are UTF-16LE, so a
byte-oriented parse or a plain `grep` over them returns nothing at all — which reads exactly like
"the data is missing". Anyone parsing those reports needs the note, so it is pinned here rather
than left to survive by luck.
"""
from __future__ import annotations

import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: The docs that document report PARSING, where the encoding note is load-bearing.
PARSING_DOCS = (
    "docs/WAVE1_FADE_EXTREME_REALTICK_RESULT.md",
    "docs/WAVE2_REALTICK_RESULTS.md",
    "docs/MQL5_CONCENTRATION_FIX.md",
)

#: The tools that actually decode it. If these stop decoding, the fact is false.
DECODING_TOOLS = ("tools/report_grid.py", "tools/mql5_concentration_fix.py")


def _read(rel: str) -> str:
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def test_every_parsing_doc_records_the_encoding_fact():
    for rel in PARSING_DOCS:
        assert "UTF-16" in _read(rel), (
            "%s must record that the tester reports are UTF-16; the fact was once stripped by a "
            "bulk edit and could not be restored (no git tree)" % rel)


def test_the_decoding_tools_still_decode_utf16():
    """The doc would be a lie if the tools stopped decoding. Pin both halves."""
    for rel in DECODING_TOOLS:
        assert "utf-16" in _read(rel).lower(), (
            "%s no longer decodes UTF-16 — the documented fact would be false" % rel)
