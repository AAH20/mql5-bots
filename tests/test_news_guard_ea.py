"""
TDD contract for the News/Calendar Guard EA — `mql5/News_Guard.mq5` (fleet bot #6).

Written BEFORE the EA. This host can COMPILE a .mq5 (Wine + metaeditor64.exe) but cannot RUN
one, so the contract is enforced against the source: the two defining behaviours of the frozen
Python reference (`src/mql5bots/news_guard.py`) have to be structurally visible in the MQL5,
not merely asserted in prose.

  1. the clock is INJECTED. The terminal clock is read in exactly one place (the `GuardNow()`
     fallback); the veto decision consults the injected value, never a bare now().
  2. a MISSING calendar FAILS CLOSED. It blocks the entry and counts the block. Failing open is
     the dangerous default: it would silently trade straight into the event.

These tests are static, and they say so. They cannot prove the EA trades correctly at runtime —
nothing on this host can. They prove the two behaviours and the fleet invariants are present and
that a regression to fail-open / bare-clock is caught. The suite's teeth were demonstrated by
mutating the shipped EA (see the wave report's mutation proof).
"""
from __future__ import annotations

import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from harness.parity import (  # noqa: E402  (path bootstrap must run first)
    REQUIRED_HANDLERS,
    REQUIRED_INVARIANTS,
    check_ea,
)
from mql5bots.news_guard import _COUNTERS, NewsGuard  # noqa: E402  (frozen reference)

EA_PATH = os.path.join(ROOT, "mql5", "Apex_NewsGuard.mq5")

# The MQL5 clock read. If any of these appear outside GuardNow() the clock is no longer injected.
BARE_CLOCKS = ("TimeCurrent", "TimeLocal", "TimeGMT")


# --------------------------------------------------------------------------- helpers


def _read(path: str = EA_PATH) -> str:
    """Read the EA source. A missing EA is a failure, not a skip."""
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def _block(src: str, header_pattern: str) -> str:
    """Return the brace-delimited body that follows `header_pattern`.

    Deliberately requires braces: an unbraced one-line branch would hide the branch's extent
    from this contract, and the fleet style braces every branch.
    """
    match = re.search(header_pattern, src)
    assert match is not None, "no branch matching %r" % header_pattern
    open_brace = src.index("{", match.end())
    between = src[match.end():open_brace]
    assert between.strip() == "", "branch %r must open a braced block" % header_pattern
    depth = 0
    for i in range(open_brace, len(src)):
        ch = src[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return src[open_brace + 1:i]
    raise AssertionError("unbalanced braces after %r" % header_pattern)


def _function(src: str, signature: str) -> str:
    """Body of the function introduced by `signature` (which includes the open paren)."""
    return _block(src, re.escape(signature) + r"[^)]*\)")


def _span(src: str, signature: str):
    """(start, end) of the whole function introduced by `signature`, braces included."""
    match = re.search(re.escape(signature) + r"[^)]*\)", src)
    assert match is not None, "no function matching %r" % signature
    open_brace = src.index("{", match.end())
    depth = 0
    for i in range(open_brace, len(src)):
        if src[i] == "{":
            depth += 1
        elif src[i] == "}":
            depth -= 1
            if depth == 0:
                return match.start(), i + 1
    raise AssertionError("unbalanced braces after %r" % signature)


def _snake_to_camel(name: str) -> str:
    head, _, tail = name.partition("_")
    return head + "".join(part.capitalize() for part in tail.split("_"))


# --------------------------------------------------------------------------- the file exists


def test_the_ea_source_exists():
    assert os.path.isfile(EA_PATH), "mql5/News_Guard.mq5 has not been written yet"


def test_the_ea_is_utf8_and_ascii_only():
    """ASCII keeps the file readable by every MetaEditor build; the reference's em dash is not
    worth a mojibake in the terminal's log."""
    src = _read()
    assert src.isascii(), "keep the EA source ASCII"


# --------------------------------------------------------------------------- the two behaviours


def test_the_clock_is_injected_never_a_bare_now():
    """Behaviour 1: the injected clock is the only time source the decision may consult."""
    src = _read()
    assert re.search(r"input\s+datetime\s+InpClockOverride\s*=", src), \
        "the clock must be an input, not a literal"
    reads = [m.start() for m in re.finditer(r"\b%s\s*\(" % BARE_CLOCKS[0], src)]
    assert len(reads) == 1, \
        "the terminal clock must be read in exactly one place, found %d" % len(reads)

    clock = _function(src, "datetime GuardNow(")
    assert "InpClockOverride" in clock, "GuardNow() must consult the injected clock"
    assert "TimeCurrent(" in clock, "the single live read belongs in the fallback"

    start = src.index("datetime GuardNow(")
    assert start <= reads[0] <= start + len(clock) + 80, \
        "TimeCurrent() must live inside GuardNow(), not somewhere else"


def test_the_event_window_reads_only_the_injected_clock():
    window = _function(_read(), "bool NewsWindowActive(")
    assert "GuardNow()" in window, "the window must be evaluated against the injected clock"
    for bare in BARE_CLOCKS:
        assert bare not in window, "%s() must not be called in the veto path" % bare


def test_two_clocks_give_two_different_answers_on_the_same_bar():
    """The Python reference's defining test, mirrored structurally: the window predicate takes
    its time from the injected clock and from nothing else, so the same bar can be inside the
    window or outside it depending only on that injection."""
    window = _function(_read(), "bool NewsWindowActive(")
    assert window.count("GuardNow()") >= 1
    assert "InpWindowBeforeMin" in window and "InpWindowAfterMin" in window


def test_missing_calendar_fails_closed_blocks_and_counts():
    """Behaviour 2: an unreadable calendar must veto, not allow."""
    veto = _function(_read(), "bool NewsVeto(")
    branch = _block(veto, r"if\s*\(\s*!\s*CalendarReadable\s*\(\s*\)\s*\)")

    assert re.search(r"\+\+\s*g_blockedNoCalendar", branch), \
        "the fail-closed path must count the block"
    assert re.search(r"return\s+true\s*;", branch), \
        "a missing calendar must VETO the entry"
    assert not re.search(r"return\s+false\s*;", branch), \
        "the missing-calendar branch must never return 'allow'"
    assert "calendar" in branch.lower(), "the veto reason must name the calendar"
    assert "closed" in branch.lower(), "the veto reason must say it failed closed"


def test_the_calendar_check_precedes_the_event_window_check():
    """Order is the whole behaviour: with the checks reversed a missing calendar would be read
    as 'no events scheduled' and the entry would be allowed through."""
    veto = _function(_read(), "bool NewsVeto(")
    assert veto.index("CalendarReadable()") < veto.index("NewsWindowActive()"), \
        "the calendar-availability check must run before the window check"


def test_an_unreadable_calendar_is_not_an_empty_calendar():
    """An empty-but-readable calendar is a legitimate 'nothing scheduled' (the reference allows
    it); an unreadable one is unknown and must fail closed. The EA must distinguish them by the
    documented error return of CalendarValueHistory, not by a value count of zero."""
    calendar = _function(_read(), "bool CalendarReadable(")
    assert "CalendarValueHistory(" in calendar
    assert re.search(r"<\s*0", calendar), \
        "CalendarReadable() must key off the function's error return (< 0)"
    window = _function(_read(), "bool NewsWindowActive(")
    assert re.search(r">\s*0", window), \
        "the window is active when at least one event was returned"


@pytest.mark.parametrize("counter", sorted(_COUNTERS))
def test_every_reference_counter_exists_in_the_ea(counter):
    """Parity of the three outcome counters with the frozen Python reference."""
    src = _read()
    assert ("g_" + _snake_to_camel(counter)) in src, \
        "reference counter %r has no MQL5 counterpart" % counter


def test_the_fetch_range_keeps_the_references_inclusive_right_edge():
    """CalendarValueHistory selects `from <= time < to` (book p1702), while the reference blocks
    when `ts - before*60 <= now <= ts + after*60` — an INCLUSIVE right edge. Without extending
    `to` by one second, an event landing exactly on the window edge would be missed and the
    reference's edge test would not hold in MQL5."""
    window = _function(_read(), "bool NewsWindowActive(")
    assert re.search(r"beforeSecs\s*\+\s*1", window), \
        "the `to` bound must be extended by one second to stay inclusive"


def test_the_veto_allows_and_counts_when_nothing_is_scheduled():
    veto = _function(_read(), "bool NewsVeto(")
    assert re.search(r"\+\+\s*g_allowed", veto), "an allowed entry must be counted"
    assert re.search(r"return\s+false\s*;", veto), "no veto means the entry proceeds"


def test_the_veto_reason_strings_match_the_reference():
    veto = _function(_read(), "bool NewsVeto(")
    assert "news window active" in veto.lower()


# --------------------------------------------------------------------------- the fleet contract


@pytest.mark.parametrize("invariant", REQUIRED_INVARIANTS)
def test_declares_every_required_invariant(invariant):
    assert ("INVARIANT: %s" % invariant) in _read()


@pytest.mark.parametrize("handler", REQUIRED_HANDLERS)
def test_defines_every_required_handler(handler):
    assert handler in _read(), "missing required handler %r" % handler


def test_the_ea_passes_the_parity_gate():
    """`check_ea` returns [] on conformance and raises RiskLimitMismatch on a wider cap."""
    limits = NewsGuard().limits
    issues = check_ea(EA_PATH, reference_limits={"max_risk_per_trade": limits.max_risk_per_trade})
    assert issues == [], "parity gate failed: %s" % issues


def test_the_ea_passes_the_static_mql5_gate():
    from tools.check_mql5 import check_file

    assert check_file(EA_PATH) == []


def test_risk_caps_are_inputs_not_constants():
    src = _read()
    for name in ("InpMaxRiskPerTrade", "InpMaxDrawdown", "InpMaxPositions", "InpMaxLot"):
        assert re.search(r"input\s+\w+\s+%s\s*=" % name, src), "%s must be an input" % name


def test_the_declared_risk_cap_matches_the_reference_limits():
    declared = re.search(r"input\s+double\s+InpMaxRiskPerTrade\s*=\s*([0-9.]+)\s*;", _read())
    assert declared is not None
    assert float(declared.group(1)) <= NewsGuard().limits.max_risk_per_trade + 1e-12


def test_order_send_is_confined_to_the_entry_and_flatten_paths():
    """`OrderSend` may appear only inside `SendEntry()` (the ENTRY path) and `FlattenAll()`
    (the close-only path, as in Risk_Governor.mq5). An `OrderSend` anywhere else - in OnTick,
    or in the veto - is a bypass of the stop-always wrapper.

    The first version of this test demanded exactly one occurrence, which the legitimate
    flatten path fails; the invariant is about the entry path, not about the raw call count.
    """
    src = _read()
    spans = [_span(src, "bool SendEntry("), _span(src, "void FlattenAll(")]
    for match in re.finditer(r"OrderSend\s*\(", src):
        assert any(start <= match.start() < end for start, end in spans), \
            "OrderSend outside SendEntry()/FlattenAll() at offset %d" % match.start()
    assert "OrderSend(" in _function(src, "bool SendEntry("), \
        "the entry wrapper must be the thing that sends the order"


def test_send_entry_refuses_a_zero_stop():
    send = _function(_read(), "bool SendEntry(")
    assert "stopDistancePoints <= 0" in send, "no entry without a non-zero stop"
    assert "req.sl" in send


def test_the_entry_path_runs_the_risk_gate_then_the_news_veto_then_the_wrapper():
    tick = _function(_read(), "void OnTick(")
    assert re.search(r"if\s*\(\s*!\s*RiskGateOpen\s*\(", tick), "OnTick must call the risk gate"
    assert re.search(r"if\s*\(\s*NewsVeto\s*\(", tick), "OnTick must branch on the news veto"
    assert tick.index("RiskGateOpen") < tick.index("NewsVeto") < tick.index("SendEntry("), \
        "order must be: risk gate -> news veto -> SendEntry"


def test_oninit_validates_the_windows_against_the_reference_range():
    """The reference rejects windows outside [0, 1440] minutes; the EA's init must too."""
    oninit = _function(_read(), "int OnInit(")
    assert "InpWindowBeforeMin" in oninit and "InpWindowAfterMin" in oninit
    assert "1440" in oninit
    assert "INIT_PARAMETERS_INCORRECT" in oninit
    assert "InpMaxRiskPerTrade" in oninit


def test_deinit_cleanup_resets_state_and_reports_the_counters():
    deinit = _function(_read(), "void OnDeinit(")
    assert "g_initialised" in deinit, "OnDeinit must release the state OnInit acquired"
    for counter in _COUNTERS:
        assert ("g_" + _snake_to_camel(counter)) in deinit, \
            "OnDeinit must report %r" % counter


def test_runtime_stats_report_only_runtime_values():
    """No hardcoded performance constant presented as measured."""
    stats = _function(_read(), "void ReportRuntimeStats(")
    assert ("AccountInfoDouble(" in stats) or ("PositionsTotal(" in stats)
    assert not re.search(r"(?i)\b(sharpe|latency|win.?rate|accuracy)\s*=", stats)


def test_the_ea_reads_no_random_source():
    """Same input, same output. A strategy that reads an RNG is not testable."""
    src = _read()
    for rng in ("MathRand", "rand()", "srand("):
        assert rng not in src, "%s makes the EA non-deterministic" % rng
