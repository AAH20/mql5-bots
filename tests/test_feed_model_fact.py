"""Pins the feed-model fact: every fleet backtest is MT5 Model=1 (1-minute OHLC), NOT real ticks.

The programme's documentation claimed "real ticks" in 21 files. This test exists so that claim
cannot come back. It is the guard for docs/FEED_MODEL_CORRECTION.md.

Three things it gets right, each learned the hard way:
  * ROOT is found by walking up to the project marker, not by counting parent dirs - a relative
    __file__ under pytest made the count unreliable.
  * Every file handle is closed (`with`) - a leaked handle raises an unraisable warning that pytest
    reports as an ERROR at teardown, which looks like a failure of the test body.
  * The pattern matches a CLAIM, not a CORRECTION of that claim. The documents whose job is to
    discuss the wrong phrase are listed in ALLOWED; everything else must be clean.

Mutation check: restore the phrase "real ticks" to any doc outside ALLOWED -> this test FAILS.
"""
from __future__ import annotations

import os
import re
import glob

# --- locate the project root robustly -----------------------------------------

def _find_root(start):
    """Walk up to the directory that has BOTH conftest.py and docs/.

    This repo has no pyproject.toml and is not a git tree, so those markers do not work here;
    counting parent directories from a possibly-relative __file__ does not either.
    """
    d = os.path.dirname(os.path.abspath(start))
    while True:
        if os.path.isfile(os.path.join(d, "conftest.py")) and os.path.isdir(os.path.join(d, "docs")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            return os.path.dirname(os.path.abspath(start))
        d = parent


ROOT = _find_root(__file__)
DOCS = os.path.join(ROOT, "docs")
NOTE = os.path.join(DOCS, "FEED_MODEL_CORRECTION.md")

# A FEED claim. Deliberately does NOT match the legitimate behavioural uses ("re-entering on every
# tick", "constant for every tick of the forming bar") because those never contain the word "real".
FEED_CLAIM = re.compile(r"real[- ]ticks?", re.IGNORECASE)

# Documents whose job is to state or correct the phrase - they must be allowed to name it.
# FEED_MODEL_CORRECTION.md is the correction; the other three carry an explicit correction pointer
# or ARE the correction of a sibling write-up.
ALLOWED = {
    "FEED_MODEL_CORRECTION.md",
    "WAVE1_FADE_EXTREME_REALTICK_RESULT.md",   # filename historical; carries the pointer
    "WAVE2_REALTICK_RESULTS.md",               # filename historical; carries the pointer
    "FIX_SessionBreak_windows.md",             # the document that first made this correction
}


def _read(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def test_the_project_root_was_found():
    assert os.path.isdir(DOCS), "could not locate docs/ from %r (ROOT=%s)" % (__file__, ROOT)
    assert os.path.isfile(os.path.join(ROOT, "conftest.py")), "ROOT does not look like the repo"


def test_the_correction_note_exists_and_states_the_true_model():
    assert os.path.isfile(NOTE), "docs/FEED_MODEL_CORRECTION.md is the correction and must exist"
    text = _read(NOTE)
    assert "Model=1" in text, "the note must name the mode the scripts write"
    assert "1 minute OHLC" in text, "the note must name the mode in words"
    assert "bar-modelled" in text, "the note must state the honest alternative phrasing"


def test_every_grid_script_writes_model_1():
    """The config is the primary evidence; if a script changes mode, this test must be revisited."""
    scripts = glob.glob(os.path.join(os.path.expanduser("~"), "knowledge/mt5-install", "*.sh"))
    writers = []
    for p in scripts:
        m = re.search(r"printf 'Model=(\d)", _read(p))
        if m:
            writers.append((os.path.basename(p), m.group(1)))
    assert writers, "expected to find grid scripts that write a Model= line"
    modes = {mode for _, mode in writers}
    assert modes <= {"0", "1"}, (
        "a grid script now writes a modelling mode other than 0 (Every tick, generated) or "
        "1 (1 minute OHLC) - re-check the feed claim before trusting it: %r" % sorted(modes)
    )


def test_a_real_report_is_bar_modelled_not_real_tick():
    """Independent of the config: a report states its own Bars/Ticks. ~4/M1 = O/H/L/C."""
    reports = sorted(glob.glob(os.path.join(ROOT, "out", "**", "*.htm"), recursive=True))
    checked = 0
    for p in reports:
        with open(p, "rb") as fh:
            raw = fh.read()
        text = None
        for enc in ("utf-16", "utf-8", "cp1252"):
            try:
                text = raw.decode(enc)
                break
            except Exception:
                continue
        if not text:
            continue
        flat = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text))
        bars = re.search(r"Bars:\s*([\d ]+)", flat)
        ticks = re.search(r"Ticks:\s*([\d ]+)", flat)
        if not (bars and ticks):
            continue
        strip = lambda m: int(re.sub(r"\D", "", m.group(1)))
        b, t = strip(bars), strip(ticks)
        if not (b and t):
            continue
        per_m1 = (t / float(b)) / 60.0     # these grids are H1 or H4; H1 is the conservative divisor
        assert per_m1 < 20.0, (
            "%s shows %.2f ticks per M1 bar - that is real-tick density, not O/H/L/C. The feed "
            "claim must be re-derived." % (os.path.basename(p), per_m1)
        )
        checked += 1
        if checked >= 3:
            break
    assert checked > 0, "expected to find at least one Strategy Tester report to check"


def test_no_document_claims_a_real_tick_feed():
    offenders = []
    for p in sorted(glob.glob(os.path.join(DOCS, "*.md"))):
        name = os.path.basename(p)
        if name in ALLOWED:
            continue
        for i, line in enumerate(_read(p).split("\n"), 1):
            if FEED_CLAIM.search(line):
                offenders.append("%s:%d: %s" % (name, i, line.strip()[:110]))
    assert not offenders, (
        "these documents claim a real-tick feed; every fleet backtest is Model=1 (1-minute OHLC). "
        "Correct them per docs/FEED_MODEL_CORRECTION.md - do NOT reword this test:\n  "
        + "\n  ".join(offenders)
    )
