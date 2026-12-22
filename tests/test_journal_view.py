"""
TDD contract for the trade-journal view.

Written before the implementation. `journal_stats` summarises a list of per-trade PnLs; every
returned metric is ``Optional[float]`` where ``None`` means NOT MEASURED — a quantity the
input genuinely cannot yield — and is never silently reported as ``0``. `render_journal_md`
is the presentation layer: it must surface that distinction, printing the literal
``NOT MEASURED`` for a None metric so a reader can never mistake a missing number for a real
zero.

Hermetic and stdlib only.
"""
from __future__ import annotations

import os
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(_HERE)
for _p in (REPO_ROOT, os.path.join(REPO_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.panel.journal_view import NOT_MEASURED, journal_stats, render_journal_md

METRIC_KEYS = {
    "win_rate",
    "profit_factor",
    "expectancy",
    "avg_win",
    "avg_loss",
    "max_consecutive_losses",
}


# --------------------------------------------------------------------------- empty / degenerate
def test_empty_pnl_list_yields_all_none_without_raising():
    stats = journal_stats([])
    assert set(stats) == METRIC_KEYS
    assert all(v is None for v in stats.values()), stats


def test_every_metric_is_none_rather_than_zero_when_unmeasurable():
    stats = journal_stats([])
    # A degenerate input must never masquerade as a measured 0.0.
    assert all(v is None for v in stats.values())
    assert not any(v == 0 for v in stats.values() if v is not None)


# --------------------------------------------------------------------------- win_rate
def test_win_rate_is_hand_verified():
    # 2 winners (10.0, 5.0) out of 4 trades -> 0.5
    assert journal_stats([10.0, -5.0, 5.0, -2.0])["win_rate"] == pytest.approx(0.5)


def test_win_rate_counts_a_single_winner_over_all_trades():
    assert journal_stats([1.0, 2.0, 3.0, -1.0])["win_rate"] == pytest.approx(0.75)


# --------------------------------------------------------------------------- profit_factor
def test_profit_factor_is_none_with_no_losses():
    assert journal_stats([1.0, 2.0, 3.0])["profit_factor"] is None


def test_profit_factor_is_gross_profit_over_gross_loss():
    # gross profit 15.0, gross loss 7.0
    assert journal_stats([10.0, -5.0, 5.0, -2.0])["profit_factor"] == pytest.approx(15.0 / 7.0)


def test_profit_factor_is_a_real_zero_when_there_is_profit_but_no_gains():
    # No winners but losers present: gross profit is genuinely 0.0, not unmeasured.
    stats = journal_stats([-1.0, -2.0])
    assert stats["profit_factor"] == pytest.approx(0.0)
    assert stats["profit_factor"] is not None


# --------------------------------------------------------------------------- expectancy / averages
def test_expectancy_is_hand_verified():
    assert journal_stats([10.0, -5.0, 5.0, -2.0])["expectancy"] == pytest.approx(2.0)


def test_avg_win_is_mean_of_winners():
    assert journal_stats([10.0, -5.0, 5.0, -2.0])["avg_win"] == pytest.approx(7.5)


def test_avg_loss_is_none_without_losers():
    assert journal_stats([1.0, 2.0, 3.0])["avg_loss"] is None


def test_avg_loss_is_mean_magnitude_of_losers():
    assert journal_stats([10.0, -5.0, 5.0, -2.0])["avg_loss"] == pytest.approx(3.5)


# --------------------------------------------------------------------------- consecutive losses
def test_max_consecutive_losses_counts_only_negative_runs():
    assert journal_stats([-1.0, -1.0, 1.0, -1.0])["max_consecutive_losses"] == pytest.approx(2.0)


def test_max_consecutive_losses_is_zero_for_an_all_winners_book():
    # A measured book with no losers has a genuine run length of 0, not an unmeasured value.
    assert journal_stats([1.0, 2.0, 3.0])["max_consecutive_losses"] == pytest.approx(0.0)


def test_max_consecutive_losses_is_none_for_empty():
    assert journal_stats([])["max_consecutive_losses"] is None


# --------------------------------------------------------------------------- render
def test_render_journal_md_prints_none_as_not_measured_exactly():
    md = render_journal_md(journal_stats([]))
    assert "NOT MEASURED" in md
    for key in METRIC_KEYS:
        assert "| %s | %s |" % (key, NOT_MEASURED) in md


def test_render_journal_md_never_prints_zero_for_a_none_metric():
    md = render_journal_md(journal_stats([]))
    # Every metric is None here, so no digit '0' may appear anywhere in the output.
    assert "0" not in md


def test_render_journal_md_distinguishes_a_real_zero_from_none():
    md = render_journal_md({"profit_factor": 0.0, "avg_loss": None})
    assert "0.0000" in md          # the real, measured zero
    assert NOT_MEASURED in md      # the unmeasured one
    assert "| avg_loss | 0" not in md


def test_render_journal_md_row_for_a_none_metric_is_not_zero():
    md = render_journal_md({"win_rate": 1.0, "profit_factor": None})
    assert "| profit_factor | %s |" % NOT_MEASURED in md
    assert "| profit_factor | 0" not in md
    assert "1.0000" in md


def test_render_journal_md_is_deterministic():
    stats = {"win_rate": 0.5, "avg_loss": None}
    assert render_journal_md(stats) == render_journal_md(stats)
