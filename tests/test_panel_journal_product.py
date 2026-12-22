"""
TDD contract for the Panel_Journal PRODUCT deepening (WAVE_LAUNCH unit P3).

Panel_Journal shipped as a six-row read-out. The product it is being deepened into is a
trade-journal statistics panel in a proven marketplace category (journal / dashboard, the
comparator being the Trade Journal & Dashboard band of roughly $50-100): a panel an account
holder attaches to a chart and reads their own book from, without it ever touching the account.

The deepening adds three things, and this file pins all three:

  1. FOUR METRIC PAGES. The panel renders one page at a time -- Performance, Distribution,
     Streaks and drawdown, Timing -- eight rows each, with Prev/Next buttons. The page list
     and the row count are declared ONCE here and cross-checked against the MQL5 source, so
     the Python mirror and the panel cannot drift apart silently.

  2. THE EXTENDED STATISTICS, computed by `journal_stats_extended()` and mirrored exactly by
     the MQL5 panel's ComputeJournal(). Every value is `Optional[float]`; None MEANS NOT
     MEASURED and is never reported as 0. The distinction the whole product rests on: an
     all-winners book has a genuinely measured max-drawdown of 0.0, while a book with no
     losers has NO profit factor at all -- and those two must not render the same way.

  3. THE READ-ONLY BOUNDARY. The panel reads the account's own deals and places no orders,
     sizes no position and holds no risk budget. `order_path_tokens()` reads that boundary
     straight out of the source, and a synthetic fixture proves the check has teeth.

Run: pytest tests/test_panel_journal_product.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import os
import re
import sys
from typing import List, Optional, Sequence, Tuple

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(_HERE)
for _p in (REPO_ROOT, os.path.join(REPO_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from harness.mq5_lint import lint_mq5  # noqa: E402
from mql5bots.panel.journal_view import (  # noqa: E402
    JOURNAL_PAGES,
    METRIC_LABELS,
    NOT_MEASURED,
    journal_stats_extended,
    render_journal_pages_md,
)

PANEL_PATH = os.path.join(REPO_ROOT, "mql5", "Panel_Journal.mq5")

# The four pages, in display order, and the eight metrics each one shows. This is the single
# declaration: the MQL5 source is cross-checked against it below.
EXPECTED_PAGES: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("Performance", ("win_rate", "profit_factor", "expectancy", "net_realised",
                     "gross_profit", "gross_loss", "payoff_ratio", "closed_trades")),
    ("Distribution", ("wins", "losses", "break_even", "avg_win", "avg_loss",
                      "largest_win", "largest_loss", "median_trade")),
    ("Streaks and drawdown", ("max_consecutive_wins", "max_consecutive_losses",
                              "max_realised_drawdown", "recovery_factor",
                              "peak_realised_pnl", "trough_realised_pnl",
                              "current_streak", "closed_trades")),
    ("Timing", ("avg_trade_duration", "avg_win_duration", "avg_loss_duration",
                "longest_trade_duration", "shortest_trade_duration",
                "timed_trades", "untimed_trades", "closed_trades")),
)

ROWS_PER_PAGE = 8

# Every metric key the extended statistics must return, whether measured or not.
EXPECTED_KEYS = frozenset(key for _title, keys in EXPECTED_PAGES for key in keys)

# The six labels the panel's original contract pinned, kept verbatim by the deepening.
ORIGINAL_LABELS = ("Win rate", "Profit factor", "Expectancy", "Average win", "Average loss",
                   "Max consecutive losses")

# Tokens that would mean the panel can reach the account. A read-only panel carries none of
# them: it reads the deal book and draws; it does not trade.
_ORDER_PATH = ("OrderSend", "OrderClose", "OrderModify", "OrderDelete", "PositionOpen",
               "PositionClose", "PositionModify", "CTrade")


def _read(path: str) -> str:
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def panel_source() -> str:
    assert os.path.isfile(PANEL_PATH), "the panel source is missing: %s" % PANEL_PATH
    return _read(PANEL_PATH)


def order_path_tokens(src: str) -> List[str]:
    """Order-path tokens present in `src` -- empty means the source cannot touch the account."""
    return [token for token in _ORDER_PATH if token in src]


def extract_body(src: str, name: str) -> Optional[str]:
    """The brace-matched body of `name`, or None when it is absent (naive, comment-blind)."""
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


def declared_int(src: str, name: str) -> Optional[int]:
    """The integer a `const int NAME = N;` declaration carries, or None."""
    m = re.search(r"\b%s\s*=\s*(\d+)\s*;" % re.escape(name), src)
    return int(m.group(1)) if m else None


# =========================================================== the Python mirror: shape


def test_the_pages_are_the_declared_pages():
    assert tuple((t, tuple(k)) for t, k in JOURNAL_PAGES) == EXPECTED_PAGES


def test_every_page_has_exactly_the_row_count_the_panel_renders():
    for title, keys in JOURNAL_PAGES:
        assert len(keys) == ROWS_PER_PAGE, "%s has %d rows, not %d" % (
            title, len(keys), ROWS_PER_PAGE)


def test_the_stats_dict_carries_every_declared_key():
    stats = journal_stats_extended([1.0, -1.0])
    assert set(stats) == EXPECTED_KEYS, sorted(EXPECTED_KEYS - set(stats))


def test_every_metric_has_a_display_label():
    for key in EXPECTED_KEYS:
        assert key in METRIC_LABELS, "no display label for %r" % key
        assert METRIC_LABELS[key].strip(), key


# =========================================================== the honesty rule (None != 0.0)


def test_an_empty_book_measures_nothing_at_all():
    stats = journal_stats_extended([])
    assert set(stats) == EXPECTED_KEYS
    assert all(v is None for v in stats.values()), {
        k: v for k, v in stats.items() if v is not None}


def test_an_empty_book_never_renders_a_zero():
    md = render_journal_pages_md(journal_stats_extended([]))
    assert NOT_MEASURED in md
    assert "0" not in md, "an unmeasured book rendered a digit: a fabricated zero"


def test_an_all_winners_book_has_a_measured_zero_drawdown_and_no_profit_factor():
    """The distinction the product exists to preserve: 0.0 is a measurement, None is not."""
    stats = journal_stats_extended([1.0, 2.0, 3.0])
    assert stats["max_realised_drawdown"] == pytest.approx(0.0)
    assert stats["max_realised_drawdown"] is not None
    assert stats["max_consecutive_losses"] == pytest.approx(0.0)
    assert stats["profit_factor"] is None      # no losers: the ratio does not exist
    assert stats["payoff_ratio"] is None       # nor does the payoff ratio
    assert stats["recovery_factor"] is None    # net / 0 drawdown is undefined
    assert stats["avg_loss"] is None
    assert stats["largest_loss"] is None
    md = render_journal_pages_md(stats)
    assert "| Max realised drawdown | 0.0000 |" in md
    assert "| Profit factor | %s |" % NOT_MEASURED in md


def test_a_book_with_no_winners_has_a_measured_zero_profit_factor():
    stats = journal_stats_extended([-1.0, -2.0])
    assert stats["profit_factor"] == pytest.approx(0.0)
    assert stats["profit_factor"] is not None
    assert stats["avg_win"] is None
    assert stats["largest_win"] is None


def test_timing_is_not_measured_when_the_panel_never_timed_anything():
    """`durations=None` means timing was not attempted -- NOT a measured zero trades timed."""
    stats = journal_stats_extended([1.0, -1.0], durations=None)
    for key in ("avg_trade_duration", "avg_win_duration", "avg_loss_duration",
                "longest_trade_duration", "shortest_trade_duration",
                "timed_trades", "untimed_trades"):
        assert stats[key] is None, key


def test_timing_that_was_attempted_and_found_nothing_is_a_measured_zero():
    stats = journal_stats_extended([1.0, -1.0], durations=[None, None])
    assert stats["timed_trades"] == pytest.approx(0.0)
    assert stats["timed_trades"] is not None
    assert stats["untimed_trades"] == pytest.approx(2.0)
    assert stats["avg_trade_duration"] is None


# =========================================================== the statistics, hand-verified

BOOK = [10.0, -5.0, 5.0, -2.0]          # gross profit 15, gross loss 7, net 8


def test_performance_page_is_hand_verified():
    stats = journal_stats_extended(BOOK)
    assert stats["win_rate"] == pytest.approx(0.5)
    assert stats["profit_factor"] == pytest.approx(15.0 / 7.0)
    assert stats["expectancy"] == pytest.approx(2.0)
    assert stats["net_realised"] == pytest.approx(8.0)
    assert stats["gross_profit"] == pytest.approx(15.0)
    assert stats["gross_loss"] == pytest.approx(7.0)
    assert stats["payoff_ratio"] == pytest.approx(7.5 / 3.5)
    assert stats["closed_trades"] == pytest.approx(4.0)


def test_distribution_page_is_hand_verified():
    stats = journal_stats_extended(BOOK)
    assert stats["wins"] == pytest.approx(2.0)
    assert stats["losses"] == pytest.approx(2.0)
    assert stats["break_even"] == pytest.approx(0.0)
    assert stats["avg_win"] == pytest.approx(7.5)
    assert stats["avg_loss"] == pytest.approx(3.5)
    assert stats["largest_win"] == pytest.approx(10.0)
    assert stats["largest_loss"] == pytest.approx(5.0)
    # sorted book [-5, -2, 5, 10] -> the two middle values are -2 and 5
    assert stats["median_trade"] == pytest.approx(1.5)


def test_streaks_and_drawdown_page_is_hand_verified():
    stats = journal_stats_extended(BOOK)
    assert stats["max_consecutive_wins"] == pytest.approx(1.0)
    assert stats["max_consecutive_losses"] == pytest.approx(1.0)
    # cumulative realised curve 10, 5, 10, 8 -> peak 10, deepest fall 10-5 = 5
    assert stats["max_realised_drawdown"] == pytest.approx(5.0)
    assert stats["recovery_factor"] == pytest.approx(8.0 / 5.0)
    assert stats["peak_realised_pnl"] == pytest.approx(10.0)
    assert stats["trough_realised_pnl"] == pytest.approx(5.0)
    assert stats["current_streak"] == pytest.approx(-1.0)


def test_a_longer_streak_is_counted_and_the_current_streak_is_signed():
    stats = journal_stats_extended([-1.0, -2.0, -3.0, 4.0, 5.0])
    assert stats["max_consecutive_losses"] == pytest.approx(3.0)
    assert stats["max_consecutive_wins"] == pytest.approx(2.0)
    assert stats["current_streak"] == pytest.approx(2.0)
    # cumulative -1, -3, -6, -2, 3 -> the high-water mark never exceeds -1, so the deepest
    # fall below it is -1 - (-6) = 5
    assert stats["max_realised_drawdown"] == pytest.approx(5.0)
    assert stats["peak_realised_pnl"] == pytest.approx(3.0)
    assert stats["trough_realised_pnl"] == pytest.approx(-6.0)


def test_a_break_even_trade_is_not_a_loss_and_ends_a_run():
    stats = journal_stats_extended([-1.0, 0.0, -1.0])
    assert stats["break_even"] == pytest.approx(1.0)
    assert stats["max_consecutive_losses"] == pytest.approx(1.0)
    assert stats["losses"] == pytest.approx(2.0)
    assert stats["win_rate"] == pytest.approx(0.0)


def test_median_of_an_odd_book_is_the_middle_trade():
    assert journal_stats_extended([5.0, -1.0, 3.0])["median_trade"] == pytest.approx(3.0)


def test_timing_page_is_hand_verified():
    stats = journal_stats_extended(BOOK, durations=[60.0, 120.0, 180.0, 240.0])
    assert stats["avg_trade_duration"] == pytest.approx(150.0)
    assert stats["avg_win_duration"] == pytest.approx(120.0)     # trades 0 and 2: 60, 180
    assert stats["avg_loss_duration"] == pytest.approx(180.0)    # trades 1 and 3: 120, 240
    assert stats["longest_trade_duration"] == pytest.approx(240.0)
    assert stats["shortest_trade_duration"] == pytest.approx(60.0)
    assert stats["timed_trades"] == pytest.approx(4.0)
    assert stats["untimed_trades"] == pytest.approx(0.0)


def test_a_partially_timed_book_counts_what_it_could_time():
    stats = journal_stats_extended(BOOK, durations=[60.0, None, 180.0, None])
    assert stats["timed_trades"] == pytest.approx(2.0)
    assert stats["untimed_trades"] == pytest.approx(2.0)
    assert stats["avg_trade_duration"] == pytest.approx(120.0)
    assert stats["avg_win_duration"] == pytest.approx(120.0)
    assert stats["avg_loss_duration"] is None


def test_durations_that_do_not_match_the_book_are_refused():
    with pytest.raises(ValueError):
        journal_stats_extended(BOOK, durations=[1.0, 2.0])


# =========================================================== the renderer


def test_the_renderer_emits_one_table_per_page():
    md = render_journal_pages_md(journal_stats_extended(BOOK, durations=[1.0] * 4))
    for title, keys in EXPECTED_PAGES:
        assert "## %s" % title in md, title
        for key in keys:
            assert "| %s |" % METRIC_LABELS[key] in md, (title, key)


def test_the_renderer_is_deterministic():
    stats = journal_stats_extended(BOOK)
    assert render_journal_pages_md(stats) == render_journal_pages_md(stats)


def test_the_renderer_never_prints_a_zero_for_an_unmeasured_metric():
    stats = journal_stats_extended([])
    md = render_journal_pages_md(stats)
    for key in EXPECTED_KEYS:
        assert "| %s | %s |" % (METRIC_LABELS[key], NOT_MEASURED) in md, key


# =========================================================== the MQL5 panel: pages


def test_the_panel_declares_the_same_pages_as_the_python_mirror():
    src = panel_source()
    for title, _keys in JOURNAL_PAGES:
        assert '"%s"' % title in src, "the panel never renders the %r page" % title


def test_the_panel_page_and_row_constants_match_the_python_mirror():
    src = panel_source()
    assert declared_int(src, "PAGE_COUNT") == len(JOURNAL_PAGES), (
        "PAGE_COUNT in the panel disagrees with JOURNAL_PAGES in the mirror")
    assert declared_int(src, "ROW_COUNT") == ROWS_PER_PAGE, (
        "ROW_COUNT in the panel disagrees with ROWS_PER_PAGE in the mirror")


def test_every_page_renderer_writes_all_eight_rows_through_format_metric():
    src = panel_source()
    for name in ("RenderPerformancePage", "RenderDistributionPage", "RenderStreaksPage",
                 "RenderTimingPage"):
        body = extract_body(src, name)
        assert body is not None, "%s() is absent" % name
        for index in range(ROWS_PER_PAGE):
            assert re.search(r"SetRowText\s*\(\s*%d\s*,\s*FormatMetric\s*\(" % index, body), (
                "%s row %d is not written through FormatMetric()" % (name, index))


def test_every_metric_label_the_mirror_declares_is_the_label_the_panel_shows():
    """The labels are the contract between the Python mirror and the panel."""
    src = panel_source()
    for key in EXPECTED_KEYS:
        label = METRIC_LABELS[key]
        assert '"%s"' % label in src, (
            "the panel never displays the label %r for %r" % (label, key))


def test_the_panel_keeps_the_original_six_labels():
    src = panel_source()
    for label in ORIGINAL_LABELS:
        assert '"%s"' % label in src, "the deepening dropped the %r row" % label


# =========================================================== the MQL5 panel: honesty


def test_the_panel_still_carries_the_not_measured_literal():
    src = panel_source()
    assert re.search(r'NOT_MEASURED\s*=\s*"NOT MEASURED"', src), (
        'the NOT_MEASURED constant must hold the exact literal "NOT MEASURED"')
    body = extract_body(src, "FormatMetric")
    assert body is not None and "measured" in body and "NOT_MEASURED" in body


def test_no_row_is_ever_written_from_a_raw_value_or_a_hardcoded_zero():
    src = panel_source()
    assert not re.search(r'SetRowText\s*\(\s*\d+\s*,\s*"0', src), (
        "a statistic row is hardcoded to a zero literal")
    written = set(int(m.group(1)) for m in
                  re.finditer(r"SetRowText\s*\(\s*(\d+)\s*,", src))
    assert written == set(range(ROWS_PER_PAGE)), sorted(written)


def test_the_timing_rows_come_from_the_accounts_own_deals():
    """A duration must be derived from the deal book, never invented."""
    src = panel_source()
    for token in ("DEAL_POSITION_ID", "DEAL_TIME", "DEAL_ENTRY_IN"):
        assert token in src, "the panel does not read %s to time a trade" % token


# =========================================================== the read-only boundary


def test_the_panel_has_no_order_path():
    found = order_path_tokens(panel_source())
    assert found == [], "the panel is not read-only: it reaches the account via %s" % found


def test_the_read_only_check_has_teeth():
    """Mirror case: a fixture that DOES trade must be caught."""
    fixture = "void OnTick() { OrderSend(req, res); }\n"
    assert order_path_tokens(fixture) == ["OrderSend"]


def test_the_panel_still_declares_its_read_only_boundary_in_words():
    src = panel_source()
    assert "read-only" in src.lower(), "the panel must state its read-only boundary"
    assert "INVARIANT: risk-limits-inputs" in src
    assert "INVARIANT: no-martingale" in src
    assert "INVARIANT: risk-gate" in src
    assert "INVARIANT: stop-always" in src


# =========================================================== the static linter


def test_lint_mq5_reports_zero_problems_on_the_deepened_panel():
    problems = lint_mq5(PANEL_PATH)
    assert problems == [], "; ".join(problems)
