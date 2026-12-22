"""
The realised / carried split as a FIRST-CLASS report field.

THE PROBLEM THIS EXISTS TO PREVENT
----------------------------------
MT5's Strategy Tester force-closes every position still open when the test window ends and writes
``end of test`` on the closing deal. Across the 49 archived real-tick per-year reports under
``docs/multi_year*/`` that boundary carry is **+16 405.81 USD of carried profit sitting on top of a
REALISED loss of -19 684.62 USD**; the reported net of -3 278.81 USD is the carry, not edge. In 28
of the 34 cells that show a winner, the top winner is a boundary close. A report that prints only
the reported net therefore *hides* where the profit came from.

So the split is not optional decoration: every report this tool prints carries, beside the
headline, the declared trade count, the strategy-closed count, the boundary-closed (carried)
count, the reported net, the carried net, the realised net and the carried/reported ratio. A report
whose TOP winner is carried is FLAGGED, and the CLI refuses a clean exit (code 3) when any report
is flagged or unmeasurable.

EVIDENCE BOUNDARY (what this is, and is not)
--------------------------------------------
- IMPLEMENTED: parsing of archived MT5 Strategy Tester ``.htm`` reports and the realised/carried
  split over their Deals tables. The parser and the boundary marker are REUSED from
  ``tools/mql5_concentration_fix`` (which itself delegates the concentration statistic to
  ``harness.evaluate.concentration``); nothing here re-derives them.
- NOT EXERCISED: no EA is run, no Strategy Tester grid is started, no market data is read and no
  trade is placed. The numbers are read from reports already on disk.
- ``None`` MEANS NOT MEASURED, never ``0.0``. A report that declares trades whose deals cannot be
  read yields ``None`` nets — a refusal to present a headline, not a "no carried profit".
- NO PERFORMANCE CLAIM. The realised net above is negative. This tool reports a measurement defect;
  it does not assert, imply or hint that any bot is profitable.

Run:  python tools/report_realised.py                    (table over docs/multi_year*/*.htm)
      python tools/report_realised.py PATH [PATH ...]    (specific reports or globs)
      python tools/report_realised.py --json             (machine-readable)
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (_REPO_ROOT, os.path.join(_REPO_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# Reuse the measured parser and the boundary marker. Do not re-derive them.
from tools.mql5_concentration_fix import (BOUNDARY_COMMENT, Report,  # noqa: E402
                                          parse_report)

#: The fields EVERY report must expose by name. Pinned by the test suite.
REQUIRED_FIELDS = (
    "declared_trades",
    "strategy_closed_trades",
    "boundary_closed_trades",
    "reported_net",
    "carried_net",
    "realised_net",
    "carried_to_reported_ratio",
)

#: Exit code when at least one report is flagged or unmeasurable. Distinct from a crash (2).
REFUSED_EXIT = 3


@dataclass(frozen=True)
class RealisedSplit:
    """One report's realised/carried split, with its flag.

    ``reported_net``, ``carried_net``, ``realised_net`` and ``carried_to_reported_ratio`` are
    ``None`` when they cannot be computed (an unreadable Deals table, or a zero reported net for
    the ratio). ``top_winner_is_carried`` is ``None`` when the report has no winner at all — the
    property is undefined, never a silent ``False``.
    """

    path: str
    bot: str
    year: Optional[int]
    symbol: Optional[str]
    declared_trades: Optional[int]
    strategy_closed_trades: int
    boundary_closed_trades: int
    reported_net: Optional[float]
    carried_net: Optional[float]
    realised_net: Optional[float]
    carried_to_reported_ratio: Optional[float]
    top_winner_is_carried: Optional[bool]
    measurable: bool
    flagged: bool
    flag_reason: str


def realised_split(report: Report) -> RealisedSplit:
    """Compute the realised/carried split for one parsed report.

    MEASURED RULE: a deal is REALISED when the strategy closed it (``sl ...`` / ``tp ...``) and
    CARRIED when the tester boundary did (``end of test``). The split is MEASURABLE only when the
    report's own declared trade count equals the number of deals parsed; a mismatch means the Deals
    table could not be read, and every net is then ``None`` rather than a ``0.0`` that would read
    as "no carried profit".
    """
    declared = report.declared_trades
    closed = report.closed_trades
    measurable = (declared is None) or (declared == closed)

    strategy_closed = len(report.realized_pnls)
    boundary_closed = len(report.carried_pnls)

    if measurable:
        reported: Optional[float] = report.reported_net
        carried: Optional[float] = report.carried_net
        realised: Optional[float] = report.realized_net
    else:
        reported = carried = realised = None

    if reported is None or reported == 0.0:
        ratio: Optional[float] = None
    else:
        ratio = abs(carried) / abs(reported) if carried is not None else None

    winners = [t for t in report.trades if t.pnl > 0.0]
    top_carried: Optional[bool] = None if not winners else report.top_winner_is_carried

    flagged = top_carried is True
    reason = ""
    if flagged:
        reason = ("top winner was closed by the TESTER BOUNDARY ('%s'), not the strategy: the "
                  "headline is carried profit" % BOUNDARY_COMMENT)

    return RealisedSplit(
        path=report.path,
        bot=report.bot,
        year=report.year,
        symbol=report.symbol,
        declared_trades=declared,
        strategy_closed_trades=strategy_closed,
        boundary_closed_trades=boundary_closed,
        reported_net=reported,
        carried_net=carried,
        realised_net=realised,
        carried_to_reported_ratio=ratio,
        top_winner_is_carried=top_carried,
        measurable=measurable,
        flagged=flagged,
        flag_reason=reason,
    )


def split_fields(split: RealisedSplit) -> Dict[str, object]:
    """The split as a flat mapping, including the seven required fields by name."""
    return {
        "bot": split.bot,
        "year": split.year,
        "symbol": split.symbol,
        "declared_trades": split.declared_trades,
        "strategy_closed_trades": split.strategy_closed_trades,
        "boundary_closed_trades": split.boundary_closed_trades,
        "reported_net": split.reported_net,
        "carried_net": split.carried_net,
        "realised_net": split.realised_net,
        "carried_to_reported_ratio": split.carried_to_reported_ratio,
        "top_winner_is_carried": split.top_winner_is_carried,
        "measurable": split.measurable,
        "flagged": split.flagged,
        "flag_reason": split.flag_reason,
    }


# ------------------------------------------------------------------------------------- render

def _num(value: Optional[float]) -> str:
    return "NOT MEASURED" if value is None else "%.2f" % value


def _ratio(value: Optional[float]) -> str:
    return "NOT MEASURED" if value is None else "%.2fx" % value


_HEADER = "%-22s %5s %8s %9s %9s %12s %12s %12s %10s %-4s" % (
    "BOT", "YEAR", "DECLARED", "STRATEGY", "CARRIED", "REPORTED$", "CARRIED$", "REALISED$",
    "RATIO", "FLAG")


def render(reports: Sequence[Report]) -> str:
    """The printed report. Every report gets exactly one row carrying all seven fields."""
    splits = [realised_split(r) for r in reports]
    lines: List[str] = []
    lines.append("REALISED / CARRIED SPLIT — no report may hide carried profit")
    lines.append(
        "Evidence boundary: reads ARCHIVED Strategy Tester .htm reports; runs no EA, no tester "
        "grid and no trade, and re-derives no market data. A value that cannot be computed prints "
        "NOT MEASURED (None), never 0.0. No performance claim is made.")
    lines.append(
        "A deal the TESTER closed at the window boundary (comment '%s') is CARRIED, not realised; "
        "reported = realised + carried. A report whose TOP winner is carried is FLAGGED."
        % BOUNDARY_COMMENT)
    lines.append("")
    lines.append(_HEADER)
    lines.append("-" * len(_HEADER))
    for s in sorted(splits, key=lambda x: (x.bot, x.year or 0, x.path)):
        lines.append("%-22s %5s %8s %9d %9d %12s %12s %12s %10s %-4s" % (
            s.bot,
            s.year if s.year is not None else "?",
            s.declared_trades if s.declared_trades is not None else "?",
            s.strategy_closed_trades,
            s.boundary_closed_trades,
            _num(s.reported_net),
            _num(s.carried_net),
            _num(s.realised_net),
            _ratio(s.carried_to_reported_ratio),
            "FLAG" if s.flagged else "-",
        ))
    lines.append("-" * len(_HEADER))
    flagged = [s for s in splits if s.flagged]
    unmeasured = [s for s in splits if not s.measurable]
    lines.append("reports: %d | flagged (top winner carried): %d | unmeasurable: %d"
                 % (len(splits), len(flagged), len(unmeasured)))
    return "\n".join(lines)


# ---------------------------------------------------------------------------------------- CLI

_DEFAULT_GLOB = os.path.join(_REPO_ROOT, "docs", "multi_year*", "*.htm")


def audit(patterns: Sequence[str]) -> List[Report]:
    """Parse every report matching any glob (sorted, de-duplicated)."""
    seen: Dict[str, Report] = {}
    for pattern in patterns:
        for path in sorted(glob.glob(pattern)):
            if path not in seen:
                seen[path] = parse_report(path)
    return [seen[k] for k in sorted(seen)]


def _payload(reports: Sequence[Report]) -> Dict[str, object]:
    splits = [realised_split(r) for r in reports]
    carried = round(sum(s.carried_net or 0.0 for s in splits), 2)
    realised = round(sum(s.realised_net or 0.0 for s in splits), 2)
    reported = round(sum(s.reported_net or 0.0 for s in splits), 2)
    return {
        "preregistration": {
            "boundary_comment": BOUNDARY_COMMENT,
            "rule": ("a deal closed by the tester boundary is CARRIED, never realised; a report "
                     "whose top winner is carried is FLAGGED; None means NOT MEASURED"),
        },
        "summary": {
            "reports": len(splits),
            "flagged": len([s for s in splits if s.flagged]),
            "unmeasurable": len([s for s in splits if not s.measurable]),
            "carried_net_usd": carried,
            "realised_net_usd": realised,
            "reported_net_usd": reported,
            "carried_to_reported_ratio": (round(abs(carried) / abs(reported), 4)
                                          if reported != 0.0 else None),
        },
        "reports": [split_fields(s) for s in splits],
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Print the realised/carried split of MT5 Strategy Tester reports.")
    parser.add_argument("reports", nargs="*", default=None,
                        help="report .htm paths or globs (default: docs/multi_year*/*.htm)")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    args = parser.parse_args(list(argv) if argv is not None else None)

    patterns = args.reports or [_DEFAULT_GLOB]
    reports = audit(patterns)
    if not reports:
        sys.stderr.write("no reports matched: %r\n" % (patterns,))
        return 2

    splits = [realised_split(r) for r in reports]
    refused = [s for s in splits if s.flagged or not s.measurable]

    if args.json:
        print(json.dumps(_payload(reports), indent=2, sort_keys=True, default=str))
    else:
        print(render(reports))
        if refused:
            print("")
            print("REFUSED: %d of %d report(s) are flagged or unmeasurable:" % (len(refused),
                                                                               len(splits)))
            for s in refused:
                why = s.flag_reason or "deals could not be read: split NOT MEASURED"
                print("  %s %s -> %s" % (s.bot, s.year, why))
    return REFUSED_EXIT if refused else 0


if __name__ == "__main__":
    raise SystemExit(main())
