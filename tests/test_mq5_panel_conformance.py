"""
Source-level conformance gate for the MQL5 panel sources (mql5/Panel*.mq5).

MetaEditor is absent from the fleet's normal path (Wine is opt-in), so a panel cannot be
compiled or run here. What CAN be proven without a toolchain is the panel's STRUCTURE, read
straight out of its source. This suite discovers every panel by name (never a hardcoded list)
and enforces the contract a chart panel must meet:

  * declares OnChartEvent  — a source that cannot receive chart events is not a panel;
  * declares OnInit and OnDeinit — setup and, crucially, teardown;
  * subscribes and unsubscribes SYMMETRICALLY — MarketBookAdd<->MarketBookRelease and
    EventSetTimer<->EventKillTimer. This matters because MQL5 keeps a per-chart subscription
    counter that the language gives you NO WAY to read back: an add with no matching release is
    an invisible leak that survives OnDeinit and, on a panel reloaded across timeframes,
    compounds. It cannot be caught at runtime, so it is caught here, statically;
  * runs no Sleep( inside an event handler — blocking a panel's event handler freezes the very
    chart it is drawing on;
  * declares at least one #property — the compile-time metadata a shippable .mq5 carries.

WHY THE SKIP IS NAMED: a sibling agent is writing the Panel*.mq5 sources in parallel with this
suite. Until one lands there is nothing to conform to, and an empty parameter set would
silently "pass". So the suite SKIPS WITH A REASON that says exactly that, rather than reporting
a green that means nothing.

The checkers are pure functions over source text, so the failure paths the task cares about
(an asymmetric subscription, and the empty-discovery skip) are exercised on synthetic fixtures
rather than on the live tree.

Run: pytest tests/test_mq5_panel_conformance.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import os
import re
from typing import List, Optional, Sequence

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MQL5_DIR = os.path.join(REPO_ROOT, "mql5")

# A panel source is any .mq5 whose basename starts with this. Underscore-prefixed files are
# scratch/template material (_TEMPLATE.mq5) and are never panels.
PANEL_PREFIX = "Panel"

# (subscribe, release) pairs the language will not reconcile for you.
SUBSCRIPTION_PAIRS = (
    ("MarketBookAdd", "MarketBookRelease"),
    ("EventSetTimer", "EventKillTimer"),
)

# Handlers that must not block the chart.
EVENT_HANDLERS = ("OnChartEvent", "OnTick", "OnInit", "OnDeinit")

SKIP_REASON = (
    "no Panel*.mq5 source found under mql5/ yet: a sibling agent is writing the MQL5 panel "
    "sources in parallel, so there is nothing to conform to; re-run once a Panel*.mq5 lands"
)


# ------------------------------------------------------------------ discovery


def discover_panels(directory: str) -> List[str]:
    """Every Panel*.mq5 directly under `directory`, sorted. Never a hardcoded list.

    Excludes underscore-prefixed scratch/template files (_TEMPLATE.mq5) and every non-panel.
    """
    found: List[str] = []
    if not os.path.isdir(directory):
        return found
    for fn in sorted(os.listdir(directory)):
        if not fn.endswith(".mq5"):
            continue
        if fn.startswith("_"):            # _TEMPLATE.mq5 and private scratch — never a panel
            continue
        if not fn.startswith(PANEL_PREFIX):
            continue
        found.append(os.path.join(directory, fn))
    return sorted(found)


PANELS = discover_panels(MQL5_DIR)


def _skip_if_no_panels(panels: Sequence[str]) -> Sequence[str]:
    """Return the panels, or skip WITH A REASON when none exist yet."""
    if not panels:
        pytest.skip(SKIP_REASON)
    return panels


def _read(path: str) -> str:
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


# ------------------------------------------------------------------ source checks (pure)


def declares(src: str, name: str) -> bool:
    """True if the source declares a function named `name`."""
    return re.search(r"\b%s\s*\(" % re.escape(name), src) is not None


def declares_property(src: str) -> bool:
    """True if the source carries at least one #property directive."""
    return re.search(r"(?m)^\s*#property\b", src) is not None


def subscription_leaks(src: str) -> List[str]:
    """Human-readable list of asymmetric subscriptions: an add with no matching release."""
    leaks: List[str] = []
    for add, release in SUBSCRIPTION_PAIRS:
        if add in src and release not in src:
            leaks.append("%s has no matching %s" % (add, release))
    return leaks


def extract_body(src: str, name: str) -> Optional[str]:
    """Return the brace-matched body of the function `name`, or None if it is absent.

    Naive brace counting (strings/comments are not lexed) — adequate for the handlers this
    suite inspects, which carry no brace-bearing literals.
    """
    m = re.search(r"\b%s\s*\(" % re.escape(name), src)
    if m is None:
        return None
    open_brace = src.find("{", m.end())
    if open_brace < 0:
        return None
    depth = 0
    for i in range(open_brace, len(src)):
        ch = src[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return src[open_brace + 1:i]
    return None


def blocking_handlers(src: str, handlers: Sequence[str] = EVENT_HANDLERS) -> List[str]:
    """Names of event handlers whose body contains a blocking Sleep( call."""
    guilty: List[str] = []
    for h in handlers:
        body = extract_body(src, h)
        if body is not None and "Sleep(" in body:
            guilty.append(h)
    return guilty


# ------------------------------------------------------------------ discovery tests


def test_discovery_excludes_template_and_non_panels(tmp_path):
    for name in ("_TEMPLATE.mq5", "_Panel_Private.mq5", "Risk_Governor.mq5", "Panel_Alpha.mq5"):
        (tmp_path / name).write_text("// scratch\n", encoding="utf-8")
    found = [os.path.basename(p) for p in discover_panels(str(tmp_path))]
    assert found == ["Panel_Alpha.mq5"], (
        "discovery must return only Panel*.mq5 and must never surface _TEMPLATE.mq5; got %r" % found)


def test_real_tree_discovery_never_surfaces_the_template():
    names = [os.path.basename(p) for p in PANELS]
    assert "_TEMPLATE.mq5" not in names
    assert all(n.startswith(PANEL_PREFIX) for n in names), names


def test_discovery_is_empty_when_directory_is_absent():
    assert discover_panels(os.path.join(MQL5_DIR, "no-such-dir")) == []


# ------------------------------------------------------------------ synthetic fixtures (RED paths)


LEAKY_PANEL = """#property strict
void OnInit() { MarketBookAdd(_Symbol); EventSetTimer(1); }
void OnDeinit(const int reason) { EventKillTimer(); }
void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam) {}
"""

CLEAN_PANEL = """#property strict
void OnInit() { MarketBookAdd(_Symbol); EventSetTimer(1); }
void OnDeinit(const int reason) { MarketBookRelease(_Symbol); EventKillTimer(); }
void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam) {}
"""

SLEEPY_PANEL = """#property strict
void OnInit() {}
void OnDeinit(const int reason) {}
void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam) { Sleep(500); }
"""


def test_synthetic_asymmetric_subscription_is_caught():
    leaks = subscription_leaks(LEAKY_PANEL)
    assert leaks == ["MarketBookAdd has no matching MarketBookRelease"], (
        "a MarketBookAdd with no MarketBookRelease must be reported as a leak; got %r" % leaks)


def test_symmetric_subscription_is_clean():
    assert subscription_leaks(CLEAN_PANEL) == []


def test_synthetic_sleep_inside_a_handler_is_caught():
    assert blocking_handlers(SLEEPY_PANEL) == ["OnChartEvent"]
    assert blocking_handlers(CLEAN_PANEL) == []


# ------------------------------------------------------------------ the skip path


def test_skip_reason_is_named_and_carried():
    assert isinstance(SKIP_REASON, str) and SKIP_REASON.strip(), "the skip must carry a reason string"
    assert "Panel" in SKIP_REASON and "mql5/" in SKIP_REASON, (
        "the skip reason must name what is missing and where; got %r" % SKIP_REASON)
    with pytest.raises(pytest.skip.Exception) as exc:
        _skip_if_no_panels([])
    assert SKIP_REASON in str(exc.value), "the skip must raise with the named reason"


# ------------------------------------------------------------------ the conformance gate


def test_panel_declares_onchartevent():
    for path in _skip_if_no_panels(PANELS):
        src = _read(path)
        assert declares(src, "OnChartEvent"), "%s declares no OnChartEvent — not a panel" % path


def test_panel_declares_oninit_and_ondeinit():
    for path in _skip_if_no_panels(PANELS):
        src = _read(path)
        assert declares(src, "OnInit"), "%s declares no OnInit" % path
        assert declares(src, "OnDeinit"), "%s declares no OnDeinit — teardown is mandatory" % path


def test_panel_subscriptions_are_symmetric():
    for path in _skip_if_no_panels(PANELS):
        leaks = subscription_leaks(_read(path))
        assert leaks == [], "%s leaks subscriptions: %s" % (path, "; ".join(leaks))


def test_panel_has_no_blocking_sleep_in_an_event_handler():
    for path in _skip_if_no_panels(PANELS):
        guilty = blocking_handlers(_read(path))
        assert guilty == [], "%s calls Sleep( inside %s" % (path, ", ".join(guilty))


def test_panel_declares_at_least_one_property():
    for path in _skip_if_no_panels(PANELS):
        assert declares_property(_read(path)), "%s declares no #property" % path
