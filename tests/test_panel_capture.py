"""TDD tests for the demo-capture report -- ``docs/media/PANEL_CAPTURE.md``.

Written BEFORE the report exists. The subject is a DOCUMENT, so a missing file has to read as
"the required statement is absent" -- an assertion -- never as a ModuleNotFoundError that proves
nothing about behaviour.

The report's subject is the demo capture the MQL5 Market category rewards: a REAL session
capture of a running terminal with the PANEL visible and at least one honest LOSING state. The
report must either produce that artifact or block it honestly. It may never substitute a
rendering for a capture: a rendering is not a session, and presenting one as the other is the
same defect as a fabricated metric.

Two tests are CROSS-CHECKS against the filesystem rather than against the prose:

  * ``test_report_and_capture_state_agree`` keeps the prose honest about whether the capture
    exists. A report that claims a capture it does not have, or disowns one it does, fails.
  * ``test_the_rendered_demo_is_named_as_a_rendering_not_as_the_capture`` proves the repo's
    existing rendering is named for what it is, so no reader can mistake one artifact for the
    other.
"""
from __future__ import annotations

import os

from harness import claim_audit as ca

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(_HERE)
REPORT = os.path.join(ROOT, "docs", "media", "PANEL_CAPTURE.md")

# The artifact the report is about. DEMO_SPEC.md names the same path; this test does not invent
# a second name for it.
CAPTURE = os.path.join(ROOT, "docs", "media", "session_capture.gif")

# The rendered comparison artifact that already exists and is NOT the capture.
RENDERING = os.path.join(ROOT, "docs", "media", "panel_demo.gif")

# The panel rows the capture must show. Panel_Risk.mq5 draws exactly these six.
PANEL_ROWS = ("risk amount", "position size", "exposure", "margin estimate",
              "money at stop", "unrealised")

# The blocking reason, VERBATIM, from the tracked Wine run's own output.
BLOCKING_VERBATIM = "wineserver crashed, please enable coredumps (ulimit -c unlimited) and restart."


def _read():
    assert os.path.exists(REPORT), "docs/media/PANEL_CAPTURE.md has not been written"
    with open(REPORT, "r", encoding="utf-8") as fh:
        return fh.read()


def _low():
    return _read().lower()


# --------------------------------------------------------------------- existence / shape

def test_report_exists_and_is_substantial():
    text = _read()
    assert len(text.splitlines()) >= 60, \
        "a capture report under 60 lines cannot state the state, the block and the requirements"
    assert text.count("\n## ") >= 5, "the report needs at least five top-level sections"


def test_report_states_the_capture_is_not_produced():
    """The capture state is the first fact a reader needs, and it must be unambiguous."""
    low = _low()
    assert "not produced" in low, \
        "the report must state the capture's state as NOT PRODUCED"


# --------------------------------------------------------------------- the blocking reason

def test_report_quotes_the_blocking_reason_verbatim():
    """A blocking reason that is paraphrased is not evidence; quote the run's own output."""
    assert BLOCKING_VERBATIM in _read(), \
        "the report must quote the blocking reason verbatim: %r" % BLOCKING_VERBATIM


def test_report_names_the_command_and_the_exit_code():
    """The reason is only checkable against the command that produced it."""
    text = _read()
    assert "terminal64.exe" in text, "the report must name the command that was run"
    assert "/config:" in text, "the report must show the exact launch command, flags included"
    assert "-15" in text, "the report must record the exit code it observed (-15)"


# ------------------------------------------------------- what the capture would have contained

def test_report_specifies_the_panel_rows_the_capture_would_show():
    low = _low()
    for row in PANEL_ROWS:
        assert row in low, "the report must specify the panel's '%s' row" % row


def test_report_specifies_the_unrealised_loss_as_a_negative_number():
    """The honest losing state is the product's whole differentiator; it is a NUMBER."""
    low = _low()
    assert "negative" in low, \
        "the report must require the unrealised loss as a NEGATIVE NUMBER"
    assert "losing state" in low, \
        "the report must name the honest losing state the capture had to contain"


def test_report_specifies_window_chrome_proving_a_running_terminal():
    low = _low()
    assert "window chrome" in low, \
        "the report must require window chrome that proves a running terminal, not a mock-up"


# --------------------------------------------------------------------- no substituted rendering

def test_report_states_no_rendering_was_substituted_for_a_capture():
    low = _low()
    assert "rendering" in low, \
        "the report must distinguish a capture from a rendering"
    assert ("not substituted" in low or "no rendering was substituted" in low), \
        "the report must state explicitly that a rendering was NOT substituted for the capture"


def test_the_rendered_demo_is_named_as_a_rendering_not_as_the_capture():
    """The rendering exists on disk; the report must name it for what it is."""
    assert os.path.exists(RENDERING), "docs/media/panel_demo.gif is the rendering being named"
    low = _low()
    assert "panel_demo.gif" in low, \
        "the report must name docs/media/panel_demo.gif as the rendering, not the capture"


# --------------------------------------------------------------------- evidence boundary / rules

def test_report_declares_an_evidence_boundary():
    low = _low()
    assert "evidence boundary" in low, "every artifact declares its boundary in the house style"
    assert ("not exercised" in low or "not implemented" in low or "stub" in low), \
        "the boundary must name what is a stub / not exercised"


def test_report_states_the_no_performance_claim_rule():
    low = _low()
    assert "no performance claim" in low, \
        "the report must carry the wave's hard constraint explicitly"


def test_report_makes_no_performance_claim():
    """The repo's own auditor is the gate. The report must come back clean."""
    assert os.path.exists(REPORT), "docs/media/PANEL_CAPTURE.md has not been written"
    problems = ca.audit_file(REPORT)
    assert problems == [], problems


# --------------------------------------------------------------------- cross-checks

def test_report_and_capture_state_agree():
    """The prose must agree with the filesystem about whether the capture was produced."""
    low = _low()
    if os.path.exists(CAPTURE):
        assert "not produced" not in low, \
            "the capture exists, so the report must not still say NOT PRODUCED"
    else:
        assert "not produced" in low, \
            "no capture on disk: the report must report it as NOT PRODUCED"


def test_report_names_the_same_capture_path_the_spec_names():
    """One named artifact, one truth: the report must name docs/media/session_capture.gif."""
    assert "docs/media/session_capture.gif" in _read(), \
        "the report must name docs/media/session_capture.gif as the artifact to produce"
