"""
Trade-journal view.

`journal_stats` aggregates a sequence of per-trade PnLs into the handful of figures a trade
journal shows. Every returned metric is ``Optional[float]``: ``None`` means NOT MEASURED — a
quantity the input genuinely cannot yield (an empty book, or no losers to average) — and is
NEVER reported as ``0``. A real, measured zero (e.g. gross profit of 0 with losses present)
stays ``0.0`` so the two cases remain distinguishable.

`render_journal_md` is the presentation layer: it renders the stats as markdown and prints the
literal ``NOT MEASURED`` for any None metric, so a reader can never mistake a missing number
for a real zero.

Hermetic and stdlib only.
"""
from __future__ import annotations

from typing import Dict, Mapping, Optional, Sequence

NOT_MEASURED = "NOT MEASURED"

# Fixed key set, so a caller can rely on every metric being present (as a value or None).
METRIC_KEYS = (
    "win_rate",
    "profit_factor",
    "expectancy",
    "avg_win",
    "avg_loss",
    "max_consecutive_losses",
)


def _max_consecutive_losses(pnls: Sequence[float]) -> int:
    """Longest run of strictly-negative PnLs. A break-even (0.0) is NOT a loss."""
    best = cur = 0
    for p in pnls:
        cur = cur + 1 if p < 0 else 0
        if cur > best:
            best = cur
    return best


def journal_stats(pnls: Sequence[float]) -> Dict[str, Optional[float]]:
    """Summarise per-trade PnLs.

    Returns a dict with the keys in ``METRIC_KEYS``. An empty book yields all-None. Metrics
    that require losers (``profit_factor``, ``avg_loss``) are None when there are no losers;
    ``avg_win`` is None when there are no winners. Everything else is measured from the book.
    """
    values = [float(p) for p in pnls]
    n = len(values)
    if n == 0:
        return {key: None for key in METRIC_KEYS}

    wins = [p for p in values if p > 0]
    losses = [-p for p in values if p < 0]  # magnitudes, so avg_loss is positive
    gross_profit = sum(wins)
    gross_loss = sum(losses)

    return {
        "win_rate": len(wins) / n,
        # No losses -> gross loss is zero and the ratio is undefined, not infinite.
        "profit_factor": (gross_profit / gross_loss) if gross_loss > 0.0 else None,
        "expectancy": sum(values) / n,
        "avg_win": (gross_profit / len(wins)) if wins else None,
        "avg_loss": (gross_loss / len(losses)) if losses else None,
        "max_consecutive_losses": float(_max_consecutive_losses(values)),
    }


def _format_value(value: Optional[float]) -> str:
    if value is None:
        return NOT_MEASURED
    if isinstance(value, float):
        return "%.4f" % value
    return str(value)


def render_journal_md(stats: Mapping[str, Optional[float]]) -> str:
    """Render journal stats as a markdown table.

    A None metric renders the literal ``NOT MEASURED``; it is never printed as ``0``.
    """
    lines = ["# Trade Journal", "", "| metric | value |", "|---|---|"]
    for name in sorted(stats):
        lines.append("| %s | %s |" % (name, _format_value(stats[name])))
    return "\n".join(lines)


# --------------------------------------------------------------------------- P3 deepening
# The product form of the journal: FOUR PAGES of eight rows, so the panel shows a trade-journal
# read-out a reader can page through rather than one six-row column. JOURNAL_PAGES is the single
# declaration of what each page shows; the MQL5 panel's PAGE_COUNT / ROW_COUNT and its row
# labels are cross-checked against it by tests/test_panel_journal_product.py, so the panel and
# this mirror cannot drift apart silently.

JOURNAL_PAGES: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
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

# Every metric the extended statistics returns, in page order, deduplicated.
ALL_METRIC_KEYS: Tuple[str, ...] = tuple(
    dict.fromkeys(key for _title, keys in JOURNAL_PAGES for key in keys))

# The label the panel displays for each metric -- the row label is part of the product, and the
# MQL5 panel is asserted to show these exact strings.
METRIC_LABELS: Dict[str, str] = {
    "win_rate": "Win rate",
    "profit_factor": "Profit factor",
    "expectancy": "Expectancy",
    "net_realised": "Net realised",
    "gross_profit": "Gross profit",
    "gross_loss": "Gross loss",
    "payoff_ratio": "Payoff ratio",
    "closed_trades": "Closed trades",
    "wins": "Wins",
    "losses": "Losses",
    "break_even": "Break-even",
    "avg_win": "Average win",
    "avg_loss": "Average loss",
    "largest_win": "Largest win",
    "largest_loss": "Largest loss",
    "median_trade": "Median trade",
    "max_consecutive_wins": "Max consecutive wins",
    "max_consecutive_losses": "Max consecutive losses",
    "max_realised_drawdown": "Max realised drawdown",
    "recovery_factor": "Recovery factor",
    "peak_realised_pnl": "Peak realised P&L",
    "trough_realised_pnl": "Trough realised P&L",
    "current_streak": "Current streak",
    "avg_trade_duration": "Average trade duration (s)",
    "avg_win_duration": "Average win duration (s)",
    "avg_loss_duration": "Average loss duration (s)",
    "longest_trade_duration": "Longest trade duration (s)",
    "shortest_trade_duration": "Shortest trade duration (s)",
    "timed_trades": "Trades timed",
    "untimed_trades": "Trades untimed",
}

# The timing rows. They are unmeasured unless the caller supplied per-trade durations at all --
# "the panel never timed anything" is NOT the same claim as "it timed nothing".
TIMING_KEYS: Tuple[str, ...] = (
    "avg_trade_duration",
    "avg_win_duration",
    "avg_loss_duration",
    "longest_trade_duration",
    "shortest_trade_duration",
    "timed_trades",
    "untimed_trades",
)


def _median(values: Sequence[float]) -> float:
    """The middle trade; for an even book, the mean of the two middle trades."""
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2 == 1:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def _longest_run(values: Sequence[float], positive: bool) -> int:
    """Longest run of trades of one sign. A break-even (0.0) ends any run."""
    best = cur = 0
    for p in values:
        hit = p > 0.0 if positive else p < 0.0
        cur = cur + 1 if hit else 0
        if cur > best:
            best = cur
    return best


def _current_streak(values: Sequence[float]) -> float:
    """The run the book ends on, signed: +N after N wins, -N after N losses, 0 after break-even."""
    last = values[-1]
    if last == 0.0:
        return 0.0
    run = 0
    for p in reversed(values):
        if (last > 0.0 and p > 0.0) or (last < 0.0 and p < 0.0):
            run += 1
        else:
            break
    return float(run) if last > 0.0 else -float(run)


def _realised_curve(values: Sequence[float]) -> Tuple[float, float, float]:
    """(max drawdown, peak, trough) of the cumulative realised-P&L curve.

    The curve is the running sum of the per-trade results, so the drawdown is a drawdown of
    CLOSED trades only -- it is not an equity or intrabar drawdown, and this docstring says so
    rather than letting a reader assume otherwise. All three are measured for a non-empty book;
    an all-winners book has a genuine drawdown of exactly 0.0.
    """
    peak = trough = cum = 0.0
    max_dd = 0.0
    for i, p in enumerate(values):
        cum += p
        if i == 0:
            peak = trough = cum
        if cum > peak:
            peak = cum
        if cum < trough:
            trough = cum
        if peak - cum > max_dd:
            max_dd = peak - cum
    return max_dd, peak, trough


def _timing_stats(values: Sequence[float],
                  durations: Optional[Sequence[Optional[float]]]) -> Dict[str, Optional[float]]:
    """The Timing page. `durations=None` means timing was never attempted: every row is None."""
    if durations is None:
        return {key: None for key in TIMING_KEYS}
    spans = list(durations)
    if len(spans) != len(values):
        raise ValueError(
            "durations must carry one entry per trade: got %d for %d trades"
            % (len(spans), len(values)))
    timed = [(p, d) for p, d in zip(values, spans) if d is not None]
    all_spans = [d for _p, d in timed]
    win_spans = [d for p, d in timed if p > 0.0]
    loss_spans = [d for p, d in timed if p < 0.0]
    return {
        "avg_trade_duration": (sum(all_spans) / len(all_spans)) if all_spans else None,
        "avg_win_duration": (sum(win_spans) / len(win_spans)) if win_spans else None,
        "avg_loss_duration": (sum(loss_spans) / len(loss_spans)) if loss_spans else None,
        "longest_trade_duration": max(all_spans) if all_spans else None,
        "shortest_trade_duration": min(all_spans) if all_spans else None,
        "timed_trades": float(len(all_spans)),
        "untimed_trades": float(len(values) - len(all_spans)),
    }


def journal_stats_extended(
        pnls: Sequence[float],
        durations: Optional[Sequence[Optional[float]]] = None,
) -> Dict[str, Optional[float]]:
    """The paged journal statistics over per-trade realised results.

    Returns every key in ``ALL_METRIC_KEYS``. ``None`` MEANS NOT MEASURED -- the book genuinely
    cannot yield the figure (an empty book, or no losers to divide by) -- and is never reported
    as ``0``. A genuinely measured zero stays ``0.0``: an all-winners book has a real drawdown of
    ``0.0`` and a real losing streak of ``0.0``, and those must not be confused with the ``None``
    a book with no losers yields for its profit factor.

    ``durations`` is optional, one entry per trade, in seconds, ``None`` where a trade could not
    be timed (e.g. its opening deal is outside the selected history window). Omitting it entirely
    means timing was not attempted and the whole Timing page is unmeasured.
    """
    values = [float(p) for p in pnls]
    n = len(values)
    if n == 0:
        return {key: None for key in ALL_METRIC_KEYS}

    wins = [p for p in values if p > 0.0]
    losses = [-p for p in values if p < 0.0]
    break_even = n - len(wins) - len(losses)
    gross_profit = sum(wins)
    gross_loss = sum(losses)
    net = sum(values)
    avg_win = (gross_profit / len(wins)) if wins else None
    avg_loss = (gross_loss / len(losses)) if losses else None
    max_dd, peak, trough = _realised_curve(values)

    stats: Dict[str, Optional[float]] = {
        "win_rate": len(wins) / n,
        # No losers -> the ratio does not exist. Not infinite, and not zero.
        "profit_factor": (gross_profit / gross_loss) if gross_loss > 0.0 else None,
        "expectancy": net / n,
        "net_realised": net,
        "gross_profit": gross_profit,
        "gross_loss": gross_loss,
        # Payoff needs BOTH an average winner and an average loser to be a ratio at all.
        "payoff_ratio": (avg_win / avg_loss) if (avg_win is not None and avg_loss) else None,
        "closed_trades": float(n),
        "wins": float(len(wins)),
        "losses": float(len(losses)),
        "break_even": float(break_even),
        "avg_win": avg_win,
        "avg_loss": avg_loss,
        "largest_win": max(wins) if wins else None,
        "largest_loss": max(losses) if losses else None,
        "median_trade": _median(values),
        "max_consecutive_wins": float(_longest_run(values, True)),
        "max_consecutive_losses": float(_longest_run(values, False)),
        "max_realised_drawdown": max_dd,
        # Net over a zero drawdown is undefined, so it is unmeasured -- not a fabricated 0.
        "recovery_factor": (net / max_dd) if max_dd > 0.0 else None,
        "peak_realised_pnl": peak,
        "trough_realised_pnl": trough,
        "current_streak": _current_streak(values),
    }
    stats.update(_timing_stats(values, durations))
    return stats


def render_journal_pages_md(stats: Mapping[str, Optional[float]]) -> str:
    """Render the paged journal statistics as markdown, one table per page.

    A ``None`` metric renders the literal ``NOT MEASURED``; it is never printed as ``0``, so a
    reader cannot mistake a missing number for a measurement.
    """
    lines = ["# Trade Journal", ""]
    for title, keys in JOURNAL_PAGES:
        lines.append("## %s" % title)
        lines.append("")
        lines.append("| metric | value |")
        lines.append("|---|---|")
        for key in keys:
            lines.append("| %s | %s |" % (METRIC_LABELS[key], _format_value(stats.get(key))))
        lines.append("")
    return "\n".join(lines).rstrip("\n")
