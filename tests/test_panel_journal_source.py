"""
Source-level contract for the trade-journal chart panel: mql5/Panel_Journal.mq5.

MetaEditor is absent from this host's normal path, so the panel cannot be compiled or run
here. What CAN be proven without a toolchain is the panel's STRUCTURE and its honesty rule,
read straight out of its source text -- which is what this suite does.

It pins the four things the panel's brief makes non-negotiable:

  1. it is a real panel -- it declares OnChartEvent, plus OnInit/OnDeinit/OnTick;
  2. its chart objects are namespaced by ChartID(), so the same panel can run on several
     charts at once (MQL5 Programming for Traders 7.1.10, p1616 -- the book names its own
     panel resources with a ChartID() suffix for exactly this reason) -- and OnDeinit
     deletes every object it created;
  3. it reads the account's own deal history (HistorySelect + HistoryDealGetDouble) and
     every statistic it cannot compute is rendered as the literal text "NOT MEASURED",
     never as 0 -- the one claim this panel must never fake;
  4. it carries no blocking Sleep( inside an event handler, and subscribes/unsubscribes
     symmetrically.

The honesty rule is checked structurally, not by trusting a comment: every metric row is
written through FormatMetric(), and FormatMetric() is asserted to return the NOT_MEASURED
constant for an unmeasured statistic. A pure helper (hardcoded_zero_rows) with its own RED
fixture proves the "never a zero" check has teeth rather than always passing.

Run: pytest tests/test_panel_journal_source.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import os
import re
from typing import List, Optional, Sequence

from harness.mq5_lint import lint_mq5

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PANEL_PATH = os.path.join(REPO_ROOT, "mql5", "Panel_Journal.mq5")

# The four handlers the panel must declare. OnInit/OnDeinit/OnTick are the fleet-wide
# handler contract; OnChartEvent is what makes a source a panel rather than an EA.
HANDLERS = ("OnInit", "OnDeinit", "OnTick", "OnChartEvent")

# (subscribe, release) pairs MQL5 will not reconcile for you: an add with no matching
# release is an invisible per-chart leak that survives OnDeinit.
SUBSCRIPTION_PAIRS = (
    ("MarketBookAdd", "MarketBookRelease"),
    ("EventSetTimer", "EventKillTimer"),
)

# The six statistics the panel must render, by the label it displays for each.
METRIC_LABELS = (
    "Win rate",
    "Profit factor",
    "Expectancy",
    "Average win",
    "Average loss",
    "Max consecutive losses",
)

# A row written with a hardcoded zero literal instead of a computed value: the defect.
_HARDCODED_ZERO_ROW = re.compile(r'SetRowText\s*\(\s*(\d+)\s*,\s*"0(?:\.0+)?"\s*\)')


# ------------------------------------------------------------------ source reading


def _read(path: str) -> str:
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def panel_source() -> str:
    """The panel's source text. A missing file is a real failure, not a skip."""
    assert os.path.isfile(PANEL_PATH), "the panel source is missing: %s" % PANEL_PATH
    return _read(PANEL_PATH)


# ------------------------------------------------------------------ pure source checks


def declares(src: str, name: str) -> bool:
    """True if the source declares a function named `name`."""
    return re.search(r"\b%s\s*\(" % re.escape(name), src) is not None


def extract_body(src: str, name: str) -> Optional[str]:
    """Return the brace-matched body of the function `name`, or None if it is absent.

    Naive brace counting (strings/comments are not lexed) -- adequate for the handlers
    inspected here, which carry no brace-bearing literals.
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


def subscription_leaks(src: str) -> List[str]:
    """Human-readable list of asymmetric subscriptions: an add with no matching release."""
    leaks: List[str] = []
    for add, release in SUBSCRIPTION_PAIRS:
        if add in src and release not in src:
            leaks.append("%s has no matching %s" % (add, release))
    return leaks


def blocking_handlers(src: str, handlers: Sequence[str] = HANDLERS) -> List[str]:
    """Names of event handlers whose body contains a blocking Sleep( call."""
    guilty: List[str] = []
    for name in handlers:
        body = extract_body(src, name)
        if body is not None and "Sleep(" in body:
            guilty.append(name)
    return guilty


def hardcoded_zero_rows(src: str) -> List[int]:
    """Row indices written with a hardcoded zero literal instead of a computed value."""
    return [int(m.group(1)) for m in _HARDCODED_ZERO_ROW.finditer(src)]


def chartid_prefixed(src: str) -> bool:
    """True if the object-name prefix is derived from ChartID() at runtime."""
    return re.search(r"g_prefix\s*=\s*[^;\n]*ChartID\s*\(\s*\)", src) is not None


# ------------------------------------------------------------------ the panel is a panel


def test_panel_source_exists():
    assert os.path.isfile(PANEL_PATH), "expected the panel source at %s" % PANEL_PATH


def test_panel_declares_every_required_handler():
    src = panel_source()
    for name in HANDLERS:
        assert declares(src, name), "%s declares no %s()" % (PANEL_PATH, name)


def test_panel_uses_the_fleet_handler_signatures():
    """The exact spellings the static conformance gates look for."""
    src = panel_source()
    for signature in ("int OnInit(", "void OnTick(", "void OnDeinit(",
                      "void OnChartEvent("):
        assert signature in src, "%s is missing the signature %r" % (PANEL_PATH, signature)


def test_panel_declares_at_least_one_property():
    src = panel_source()
    assert re.search(r"(?m)^\s*#property\b", src), "no #property directive in %s" % PANEL_PATH


def test_panel_carries_the_book_reference():
    src = panel_source()
    assert "BOOK-REF:" in src, "no BOOK-REF provenance line in %s" % PANEL_PATH
    assert "7.1.10" in src and "1616" in src, (
        "the BOOK-REF must name section 7.1.10 on p1616 (panel resources and buttons)")


# ------------------------------------------------------------------ ChartID() namespace


def test_object_prefix_is_derived_from_chart_id():
    src = panel_source()
    assert "ChartID()" in src, "the object prefix must come from ChartID()"
    assert chartid_prefixed(src), (
        "g_prefix must be assigned from ChartID() so the panel can run on several charts")


def test_ondeinit_deletes_the_prefixed_objects():
    """Every object the panel creates is prefixed, so the prefixed delete is exact."""
    body = extract_body(panel_source(), "OnDeinit")
    assert body is not None, "OnDeinit is absent"
    assert "ObjectsDeleteAll" in body, "OnDeinit must delete the objects the panel created"
    assert "g_prefix" in body, (
        "the delete must be scoped to the panel's own ChartID()-derived prefix")
    assert "EventKillTimer" in body, "OnDeinit must release the timer subscription"


# ------------------------------------------------------------------ subscriptions / blocking


def test_subscriptions_are_symmetric():
    leaks = subscription_leaks(panel_source())
    assert leaks == [], "%s leaks subscriptions: %s" % (PANEL_PATH, "; ".join(leaks))


def test_no_sleep_inside_an_event_handler():
    guilty = blocking_handlers(panel_source())
    assert guilty == [], "%s calls Sleep( inside %s" % (PANEL_PATH, ", ".join(guilty))


def test_panel_never_calls_sleep_at_all():
    assert "Sleep(" not in panel_source(), "a panel must never block the chart's event loop"


# ------------------------------------------------------------------ the history read


def test_panel_reads_the_account_deal_history():
    src = panel_source()
    assert "HistorySelect(" in src, "the panel must read deal history via HistorySelect()"
    assert "HistoryDealsTotal()" in src, "the panel must enumerate deals"
    assert "HistoryDealGetDouble(" in src, (
        "the panel must read each deal's realised result via HistoryDealGetDouble()")
    for prop in ("DEAL_PROFIT", "DEAL_SWAP", "DEAL_COMMISSION"):
        assert prop in src, "the realised result must include %s" % prop


# ------------------------------------------------------------------ the honesty rule


def test_not_measured_literal_is_present():
    src = panel_source()
    assert '"NOT MEASURED"' in src, (
        'the panel must contain the literal text "NOT MEASURED" for uncomputable statistics')


def test_every_metric_row_is_written_through_format_metric():
    """Structural proof of the honesty rule: no metric is written from a raw value."""
    src = panel_source()
    for index in range(len(METRIC_LABELS)):
        assert re.search(r"SetRowText\s*\(\s*%d\s*,\s*FormatMetric\s*\(" % index, src), (
            "row %d is not written through FormatMetric()" % index)


def test_format_metric_returns_not_measured_for_an_unmeasured_statistic():
    src = panel_source()
    body = extract_body(src, "FormatMetric")
    assert body is not None, "FormatMetric() is absent"
    assert "measured" in body, "FormatMetric() must branch on the measured flag"
    assert "NOT_MEASURED" in body, (
        "FormatMetric() must return the NOT MEASURED constant for an unmeasured statistic")


def test_the_unmeasured_path_returns_the_literal_text():
    """The constant FormatMetric() returns must be exactly the literal text."""
    src = panel_source()
    assert re.search(r'NOT_MEASURED\s*=\s*"NOT MEASURED"', src), (
        'the NOT_MEASURED constant must hold the exact literal "NOT MEASURED"')


def test_every_metric_label_is_rendered():
    src = panel_source()
    for label in METRIC_LABELS:
        assert '"%s"' % label in src, "the panel never renders the %r statistic" % label


def test_no_row_is_written_with_a_hardcoded_zero():
    """The defect this panel exists to avoid: an unmeasured statistic shown as 0."""
    assert hardcoded_zero_rows(panel_source()) == [], (
        "a statistic row is hardcoded to a zero literal instead of a computed value")


def test_the_hardcoded_zero_check_has_teeth(tmp_path):
    """Mirror case: a fixture that DOES hardcode a zero must be caught."""
    fixture = tmp_path / "Leaky_Panel.mq5"
    fixture.write_text(
        "void RefreshPanel()\n  {\n   SetRowText(1, \"0.0000\");\n   SetRowText(2, "
        "FormatMetric(expectancy));\n  }\n",
        encoding="utf-8")
    assert hardcoded_zero_rows(_read(str(fixture))) == [1]


# ------------------------------------------------------------------ the static linter


def test_lint_mq5_reports_zero_problems():
    problems = lint_mq5(PANEL_PATH)
    assert problems == [], "harness.mq5_lint found problems in %s: %s" % (
        PANEL_PATH, "; ".join(problems))


def test_lint_mq5_is_not_vacuous_on_a_broken_fixture(tmp_path):
    """Prove the linter can fail, so its green on the real panel means something."""
    broken = tmp_path / "Broken_Panel.mq5"
    broken.write_text(
        "#property strict\n"
        "void OnChartEvent(const int id, const long &l, const double &d, const string &s)\n"
        "  {\n   Sleep(50);\n  }\n",
        encoding="utf-8")
    assert lint_mq5(str(broken)) != [], "the linter flagged nothing on a broken fixture"
