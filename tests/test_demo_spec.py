"""TDD tests for the DEMO SPEC -- ``docs/media/DEMO_SPEC.md``.

Written BEFORE the spec exists. They must fail first, and fail as ASSERTIONS: the subject
is a document, so a missing file has to read as "the required section is absent", never as
an import error that proves nothing about behaviour.

The spec's subject is the demo artifact the MQL5 Market category rewards: a REAL session
capture with the position drawn, entry / stop / target and the money at each level
labelled, and at least one honest losing state. A rendered layout is not a capture; a
metrics table is not a demo.

Two tests here are CROSS-CHECKS against the tree rather than against the prose:

  * ``test_the_on_chart_overlay_is_still_not_implemented_in_mql5`` greps the shipped
    ``.mq5``/``.mqh`` for level-drawing objects and for the position level reads. The spec
    declares the overlay is not implemented; this test proves that declaration is true
    today, and fails the moment a later unit implements it -- which is the point, because
    the spec's evidence boundary would then be stale.
  * ``test_spec_and_capture_state_agree`` keeps the prose honest about whether the capture
    exists. A spec that claims a capture it does not have, or disowns one it does, fails.
"""
from __future__ import annotations

import os

from harness import claim_audit as ca

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(_HERE)
SPEC = os.path.join(ROOT, "docs", "media", "DEMO_SPEC.md")
MQL5 = os.path.join(ROOT, "mql5")

# The artifact the spec specifies. The spec names it; the test does not invent a second name.
CAPTURE = os.path.join(ROOT, "docs", "media", "session_capture.gif")

# Level-drawing objects a real on-chart overlay would need, and the position reads that
# carry the entry / stop / target prices it would label.
_DRAW_OBJECTS = ("OBJ_HLINE", "OBJ_TREND", "OBJ_ARROW")
_LEVEL_READS = ("POSITION_TP", "POSITION_SL", "POSITION_PRICE_OPEN")


def _read_spec():
    assert os.path.exists(SPEC), "docs/media/DEMO_SPEC.md has not been written"
    with open(SPEC, "r", encoding="utf-8") as fh:
        return fh.read()


def _low():
    return _read_spec().lower()


def _mql5_sources():
    out = []
    for dirpath, _dirnames, filenames in os.walk(MQL5):
        for name in sorted(filenames):
            if name.endswith((".mq5", ".mqh")):
                out.append(os.path.join(dirpath, name))
    return out


# --------------------------------------------------------------------- existence / shape

def test_spec_exists_and_is_substantial():
    text = _read_spec()
    assert len(text.splitlines()) >= 100, "a demo spec under 100 lines cannot specify a capture"
    assert text.count("\n## ") >= 6, "the spec needs at least six top-level sections"


def test_spec_is_not_a_metrics_table():
    """The manifest's own warning: a metrics table is NOT a demo, and a reader can tell."""
    low = _low()
    assert "a metrics table is not a demo" in low or "not a metrics table" in low, \
        "the spec must say outright that a metrics table is not a demo"


# --------------------------------------------------------------------- the required content

def test_spec_requires_the_position_drawn_with_its_levels():
    low = _low()
    for token in ("entry", "stop", "target"):
        assert token in low, "the capture must label the %s level" % token
    assert "money" in low, "the capture must label the money at each level"
    assert "per level" in low, "money must be labelled PER LEVEL, not as one aggregate"


def test_spec_requires_at_least_one_losing_state():
    low = _low()
    assert "losing state" in low, "the spec must require at least one honest losing state"
    assert "unrealised" in low or "unrealized" in low, \
        "the live unrealised loss is the product's whole promise and must appear"


def test_spec_requires_the_panel_readout_rows():
    low = _low()
    for row in ("risk amount", "position size", "exposure", "margin"):
        assert row in low, "the capture must show the panel's '%s' row" % row


def test_spec_requires_a_real_session_not_a_rendering():
    low = _low()
    assert "real session" in low, "the artifact must be a real session capture"
    assert "rendering" in low, "the spec must distinguish a capture from a rendering"


def test_spec_cites_the_competitor_hero_labels_verbatim():
    """The category benchmark is a real screenshot; its right-edge labels are the bar."""
    text = _read_spec()
    for label in ("1.16692", "1.16315", "1.16192"):
        assert label in text, "the spec must quote the category benchmark label %s" % label


def test_spec_states_the_no_performance_claim_rule():
    low = _low()
    assert "no performance claim" in low, \
        "the spec must carry the wave's hard constraint explicitly"


def test_spec_declares_an_evidence_boundary():
    low = _low()
    assert "evidence boundary" in low, "every artifact declares its boundary in the house style"
    assert "not exercised" in low or "not implemented" in low or "stub" in low, \
        "the boundary must name what is a stub / not exercised"


# --------------------------------------------------------------------- cross-checks

def test_the_on_chart_overlay_is_still_not_implemented_in_mql5():
    """The spec says the overlay is not implemented. Prove it against the shipped sources."""
    assert "not implemented in the shipped mql5" in _low(), \
        "the spec must declare that the level overlay is not implemented in the shipped MQL5"
    sources = _mql5_sources()
    assert len(sources) >= 10, "the census is too small to prove anything"
    hits = []
    for path in sources:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            body = fh.read()
        # ONLY the price-line objects. Reading a position's own levels is NOT the overlay: the
        # panel legitimately reads POSITION_SL/TP/PRICE_OPEN to DISPLAY them as text rows.
        # Conflating "reads a level" with "draws a price line" made this guard trip on the panel.
        for token in _DRAW_OBJECTS:
            if token in body:
                hits.append("%s: %s" % (os.path.relpath(path, ROOT), token))
    assert hits == [], (
        "a price line now exists in MQL5 (%s) -- update the spec's evidence boundary" % hits
    )


def test_the_panel_reads_a_positions_own_levels():
    """The OTHER half of the boundary, pinned so the re-pointed guard above cannot let the spec
    understate what actually ships. If the reads disappear, the spec is wrong the other way."""
    sources = _mql5_sources()
    hits = []
    for path in sources:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            body = fh.read()
        for token in _LEVEL_READS:
            if token in body:
                hits.append(token)
    assert hits, (
        "the panel must read a position's own levels to display them; if that changed, the spec "
        "boundary must be updated rather than silently left standing"
    )


def test_spec_and_capture_state_agree():
    """The prose must agree with the filesystem about whether the capture was produced."""
    low = _low()
    exists = os.path.exists(CAPTURE)
    if exists:
        assert "not produced" not in low, \
            "the capture exists, so the spec must not still say NOT PRODUCED"
    else:
        assert "not produced" in low, \
            "no capture on disk: the spec must report it as NOT PRODUCED"


def test_spec_makes_no_performance_claim():
    """The repo's own auditor is the gate. The spec must come back clean."""
    assert os.path.exists(SPEC), "docs/media/DEMO_SPEC.md has not been written"
    problems = ca.audit_file(SPEC)
    assert problems == [], problems


def test_the_named_capture_has_no_stale_sibling():
    """One named artifact, one truth: the spec must name the capture the test checks."""
    assert "docs/media/session_capture" in _read_spec(), \
        "the spec must name docs/media/session_capture.gif as the artifact to produce"
