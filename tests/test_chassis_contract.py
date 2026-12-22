"""
Wave 0 — CHASSIS CONTRACT (EA side).

The Python side already has a registry-parametrized contract suite
(`tests/test_conformance.py`) and the sizing header has its own structural gate
(`tests/test_include_conformance.py`). What NEITHER of them proves is the thing that
actually cost this session real time:

  (A) An EA that can open a position must route its size through the ONE shared sizing
      header — `mql5/include/RiskCalc.mqh` -> `RiskLots()` — instead of hand-rolling it.
      This is the "half-built product" defect: a shared module can be written, gated and
      correct while every caller ignores it and re-implements the same computation. The
      two implementations then disagree, and the disagreement is discovered in the
      Strategy Tester as `not enough money` on 100% of entries.

  (B) An EA must not write an unbounded per-tick sink inside OnTick. Measured on real
      ticks: one EA logging per tick produced 1,458,339 log lines / 388 MB and consumed
      3.8 GB of disk before it was killed. `lint_mq5` does not cover this.

Both rules are about ABSENCE of a defect, so they are asserted over the SOURCE.

SCOPING — this is the part that makes the gate correct rather than noisy:
  * Only EAs that can actually enter a position are held to (A). A panel, a recorder, or
    the template has no entry and must not be forced to pull in a sizing header.
  * Only WRITES inside the OnTick body are held to (B); OnInit/OnDeinit writes are
    bounded by construction.

The pure predicates are exercised on synthetic fixtures so their RED paths are proven
independently of the live tree.

Run: pytest tests/test_chassis_contract.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import os
import re
from typing import List, Tuple

import pytest

from harness.mq5_lint import _blank, _find_functions, iter_ea_files

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MQL5_DIR = os.path.join(REPO_ROOT, "mql5")

SIZING_HEADER = "RiskCalc.mqh"
SIZING_ENTRY = "RiskLots("

# An EA "can enter" if it places an order or opens a position via either the raw API or
# the CTrade wrapper.
_ENTRY_RE = re.compile(
    r"\bOrderSend\s*\(|\bPositionOpen\s*\(|\btrade\.Buy\s*\(|\btrade\.Sell\s*\(",
)

# A "sink" is an unbounded write — anything that emits output or persists a record, and so
# scales with call count. `RecordDecision` is the audit-recorder entry point: the MEASURED
# runaway (362,702 records by day 89, ~1.46M/year, 388 MB of log) went through exactly that
# path, not through PrintFormat. A rule that only covers Print* would not have caught it.
_SINK_RE = re.compile(
    r"\bPrintFormat\s*\(|\bPrint\s*\(|\bFileWrite\s*\(|\bComment\s*\(|\bRecordDecision\s*\(",
)


def _read(path: str) -> str:
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


# ---------------------------------------------------------------- pure predicates


def includes_sizing_header(src: str) -> bool:
    """True if the source pulls in the one shared sizing header."""
    return re.search(r"""(?m)^\s*#include\s*[<"].*%s[>"]""" % re.escape(SIZING_HEADER), src) is not None


def calls_sizing_entry(src: str) -> bool:
    """True if the source routes its size through RiskLots()."""
    return SIZING_ENTRY in src


def can_enter(src: str) -> bool:
    """True if the source can open a position."""
    return _ENTRY_RE.search(_blank(src)) is not None


def _enclosing_conditionals(body: str) -> List[Tuple[int, int]]:
    """Brace ranges in `body` introduced by a conditional/loop header.

    Returns (open_brace, close_brace) index pairs for every block whose header line
    contains `if(`, `else`, `switch(`, `for(` or `while(`. A write inside one of these
    ranges executes conditionally and therefore cannot be a bare per-tick sink.
    """
    header_re = re.compile(r"\b(?:if|else|switch|for|while)\b")
    ranges: List[Tuple[int, int]] = []
    for open_idx, ch in enumerate(body):
        if ch != "{":
            continue
        # the header is the text between the previous statement terminator and this brace
        prev = max(body.rfind(";", 0, open_idx), body.rfind("{", 0, open_idx),
                   body.rfind("}", 0, open_idx))
        header = body[prev + 1:open_idx]
        if header_re.search(header):
            depth = 0
            for j in range(open_idx, len(body)):
                if body[j] == "{":
                    depth += 1
                elif body[j] == "}":
                    depth -= 1
                    if depth == 0:
                        ranges.append((open_idx, j))
                        break
    return ranges


def unguarded_sinks_in_handler(src: str, handler: str = "OnTick") -> List[int]:
    """Line numbers of BARE (unconditional) writes inside `handler`.

    The defect this catches is the shape of the measured runaway: a write with no
    enclosing conditional at all, so it executes on every tick. A write inside ANY
    conditional — an `if`, a `switch`, a loop — is conditional execution and is NOT
    flagged; that includes the documented once-per-bar gate
    (`if(iTime(..) != lastBar)`) and ordinary veto/refusal branches.
    """
    blanked = _blank(src)
    funcs = dict((name, (start, end)) for name, start, end in _find_functions(blanked))
    if handler not in funcs:
        return []
    start, end = funcs[handler]
    # Scan the BLANKED body: `_blank` preserves offsets and newlines, so line numbers still
    # map to the original file, while commented-out code (`// Was: RecordDecision(...)`) and
    # string/char literals can no longer produce a match. Both were real false positives.
    body = blanked[start:end]
    conditionals = _enclosing_conditionals(body)

    hits: List[int] = []
    for m in _SINK_RE.finditer(body):
        inside = any(a <= m.start() <= b for a, b in conditionals)
        if not inside:
            hits.append(src[:start].count("\n") + body[: m.start()].count("\n") + 1)
    return hits


def chassis_violations(path: str) -> Tuple[List[str], List[str]]:
    """Return (sizing_violations, sink_violations) for one EA source file."""
    src = _read(path)
    sizing: List[str] = []
    if can_enter(src):
        if not includes_sizing_header(src):
            sizing.append(
                "%s opens a position but does not #include %s — it is hand-rolling its size"
                % (os.path.basename(path), SIZING_HEADER)
            )
        if not calls_sizing_entry(src):
            sizing.append(
                "%s opens a position but never calls %s — sizes bypass the shared header"
                % (os.path.basename(path), SIZING_ENTRY)
            )
    sinks = [
        "%s:%d unbounded write inside OnTick (needs a once-per-bar gate)"
        % (path, ln)
        for ln in unguarded_sinks_in_handler(src, "OnTick")
    ]
    return sizing, sinks


# ---------------------------------------------------------------- pure-fixture RED paths


FIXTURE_ENTRY_NO_HEADER = """
#include <Trade/Trade.mqh>
void OnTick()
{
   double lots = 0.1;
   trade.Buy(lots, _Symbol, 0.0, 0.0, sl);
}
"""

FIXTURE_CONFORMANT = """
#include <Trade/Trade.mqh>
#include "RiskCalc.mqh"
void OnTick()
{
   if(is_new_bar)
   {
      double lots = RiskLots(equity, risk_pct, stop_distance, _Symbol);
      trade.Buy(lots, _Symbol, 0.0, 0.0, sl);
   }
}
"""

FIXTURE_PANEL_NO_ENTRY = """
void OnTick()
{
   Comment("panel");
}
"""

FIXTURE_PER_TICK_SINK = """
#include "RiskCalc.mqh"
void OnTick()
{
   double lots = RiskLots(1.0, 2.0, 3.0, "EURUSD");
   PrintFormat("lots=%f", lots);
}
"""

FIXTURE_GATED_SINK = """
#include "RiskCalc.mqh"
void OnTick()
{
   if(is_new_bar)
   {
      PrintFormat("bar=%s", TimeToString(TimeCurrent()));
   }
}
"""

# The REAL shape from Apex_AuditTrail.mq5: a bar gate expressed as a timestamp
# comparison, not a boolean named `new_bar`. This false-positived once already.
FIXTURE_ITIME_GATED_SINK = """
#include "RiskCalc.mqh"
void OnTick()
{
   static datetime diagBar = 0;
   if(iTime(_Symbol, PERIOD_H1, 1) != diagBar)
   {
      diagBar = iTime(_Symbol, PERIOD_H1, 1);
      PrintFormat("DIAG bar=%s close=%.5f", TimeToString(iTime(_Symbol, PERIOD_H1, 1)), close);
   }
}
"""

# The shape of the measured runaway: NO conditional at all, fires every tick.
FIXTURE_BARE_RUNAWAY = """
#include "RiskCalc.mqh"
void OnTick()
{
   RecordDecision("hold", 0.0, "no setup");
   PrintFormat("tick %s", TimeToString(TimeCurrent()));
}
"""


def test_pure_can_enter_detects_entry_and_ignores_a_panel():
    assert can_enter(FIXTURE_ENTRY_NO_HEADER)
    assert not can_enter(FIXTURE_PANEL_NO_ENTRY)


def test_pure_header_and_entry_predicates():
    assert includes_sizing_header(FIXTURE_CONFORMANT)
    assert calls_sizing_entry(FIXTURE_CONFORMANT)
    assert not includes_sizing_header(FIXTURE_ENTRY_NO_HEADER)
    assert not calls_sizing_entry(FIXTURE_ENTRY_NO_HEADER)


def test_pure_per_tick_sink_is_flagged_and_a_gated_sink_is_not():
    assert unguarded_sinks_in_handler(FIXTURE_PER_TICK_SINK, "OnTick"), (
        "an ungated write in OnTick must be flagged as a per-tick sink")
    assert unguarded_sinks_in_handler(FIXTURE_GATED_SINK, "OnTick") == [], (
        "a write behind a boolean once-per-bar gate must NOT be flagged")


def test_pure_a_timestamp_comparison_gate_is_recognised():
    """Regression: this exact shape was wrongly flagged as a per-tick sink."""
    assert unguarded_sinks_in_handler(FIXTURE_ITIME_GATED_SINK, "OnTick") == [], (
        "a write behind `if(iTime(...) != lastBar)` is gated and must NOT be flagged")


def test_pure_a_bare_unconditional_write_is_still_flagged():
    """The measured-runaway shape must remain caught by the corrected predicate."""
    hits = unguarded_sinks_in_handler(FIXTURE_BARE_RUNAWAY, "OnTick")
    assert len(hits) == 2, "both bare writes must be flagged; got %r" % hits


def test_pure_a_panel_with_no_entry_is_not_forced_to_include_the_header():
    src = FIXTURE_PANEL_NO_ENTRY
    assert not can_enter(src)


# ---------------------------------------------------------------- the live-tree gate


def _eas() -> List[str]:
    files = sorted(iter_ea_files(MQL5_DIR))
    return [f for f in files if not os.path.basename(f).startswith("_")]


def test_the_fleet_has_ea_sources_to_check():
    # Guard against a vacuous pass: os.walk over a FILE path yields nothing and a gate
    # handed the wrong path reports a clean zero.
    files = _eas()
    assert files, "no EA sources discovered under %s — the walker or the path is wrong" % MQL5_DIR


@pytest.mark.xfail(
    strict=True,
    reason=(
        "KNOWN GAP, deliberately not closed in Wave 0. `mql5/include/RiskCalc.mqh` owns "
        "position sizing, but six EAs hand-roll an equivalent (each has its own "
        "RiskBasedLots + MarginCapLots). The duplication is real, but the two are NOT "
        "interchangeable: the EAs cap at 90% of FREE margin (a commission/swap/gap buffer) "
        "and floor at SYMBOL_VOLUME_MIN, while RiskLots takes a percentage risk_pct and has "
        "no such buffer. The EA version is the one PROVEN on the 1-minute-OHLC grid (0 'not enough "
        "money', 12 grid cells). Closing this is a two-part change, not a bulk edit: "
        "(1) extend RiskCalc.mqh to expose the free-margin buffer and the min-volume floor; "
        "(2) rewire the EAs behind a parity test, recompiling and re-running the grid to "
        "prove no regression. strict=True means this test FAILS the moment the gap closes, "
        "so the marker cannot be forgotten."
    ),
)
def test_every_entering_ea_routes_its_size_through_the_shared_header():
    offenders: List[str] = []
    for path in _eas():
        sizing, _ = chassis_violations(path)
        offenders.extend(sizing)
    assert not offenders, (
        "the one shared sizing header is being bypassed; the module exists and is gated, "
        "so a bypass is a SECOND implementation of the same computation:\n  "
        + "\n  ".join(offenders)
    )


def test_no_ea_writes_an_unbounded_per_tick_sink():
    offenders: List[str] = []
    for path in _eas():
        _, sinks = chassis_violations(path)
        offenders.extend(sinks)
    assert not offenders, (
        "unbounded per-tick write(s) — measured cost on 1-minute-OHLC bars was 1.45M lines / "
        "388 MB / 3.8 GB of disk:\n  " + "\n  ".join(offenders)
    )
