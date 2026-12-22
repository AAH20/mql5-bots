"""
MQL5 FX fleet — the 100-percent single-trade concentration defect: diagnosis, evidence, fix.

THE DEFECT (as stated in the wave manifest)
-------------------------------------------
In every profitable year of the real-tick grid, exactly ONE trade produced 100 percent of the
year's gross profit (GoldTrend 2024: 46 trades, 1 winner). A book whose whole edge is one trade
per year is not a strategy; it is a coin flip with a calendar attached.

THE MECHANISM (measured here, from the reports themselves — not inferred)
-----------------------------------------------------------------------
MT5's Strategy Tester force-closes every position still open when the test window ends, and
writes the comment ``end of test`` on that closing deal. Across the 49 archived per-year reports
under ``docs/multi_year*/``, **every** bot except ``Apex_FadeExtreme`` carries its winning
position to the boundary: the top winner's closing comment is ``end of test``. FadeExtreme is the
only bot whose winners exit on ``tp``, and it is the only bot that is not concentrated.

So the concentration is not merely "one lucky trade". It is **one UN-EXITED trade**: the fleet's
gross profit is an open position marked to market at an arbitrary calendar date, and the sign of
a year flips if the window moves by weeks. That is the mechanism the fix has to address, and it
is why the fix below is a MEASUREMENT rule first and an EA change second.

THE FIX (pre-registered — the constants below were fixed before the audit was run)
----------------------------------------------------------------------------------
F1  REALISED vs CARRIED. A deal closed by the strategy (``sl ...``, ``tp ...``) is REALISED. A
    deal closed by the tester boundary (``end of test``) is CARRIED. A cell's result is its
    REALISED net; carried P&L is reported separately and never counted as profit.
F2  CONCENTRATION ON THE REALISED BOOK. The statistic is the largest realised winner's share of
    REALISED gross profit. No realised winner means the share is ``None`` — NOT MEASURED, which
    is a REFUSAL, never a pass and never ``0.0``.
F3  THE GATE. A bot is accepted only on ``>= 4 of 6`` profitable years AND a max realised share
    ``< 30%`` (the acceptance rule already written into ``docs/EIGHT_BOT_SPEC.md``).
F4  THE EA REMEDIATION — NOT TESTABLE IN THIS UNIT. See ``REMEDIATION_STATUS`` below.

Numbers are read from the archived reports by :func:`parse_report`; nothing is estimated.
Reuses ``harness.evaluate.concentration`` rather than re-implementing the statistic.

Run:  python tools/mql5_concentration_fix.py            (table + diagnosis + verdicts)
      python tools/mql5_concentration_fix.py --json     (the same, machine-readable)
"""
from __future__ import annotations

import argparse
import glob
import html
import json
import os
import re
import sys
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (_REPO_ROOT, os.path.join(_REPO_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# Reuse the validated statistic. The fleet's concentration must mean the SAME thing as the
# objective's concentration term, or the gate and the objective can disagree about one book.
from harness.evaluate import concentration as _concentration   # noqa: E402

# ---------------------------------------------------------------------------- PRE-REGISTRATION
# Registered before the audit was run. Do not tune these to the result.

#: The comment MT5 writes on a position the TESTER closed at the end of the test window.
BOUNDARY_COMMENT = "end of test"

#: The largest single-trade share of gross profit at which a book is treated as diversified.
FREE_SHARE = 0.30

#: Acceptance rule from docs/EIGHT_BOT_SPEC.md: >= MIN_POSITIVE_YEARS of MIN_YEARS positive.
MIN_YEARS = 6
MIN_POSITIVE_YEARS = 4

#: The one part of the fix that this unit cannot validate, and why. Reported, never claimed.
REMEDIATION_STATUS = (
    "NOT TESTABLE IN THIS UNIT: closing F1-F3 is a measurement fix and is validated below "
    "against the archived reports. F4 (changing the EA so it never carries a position to the "
    "test boundary) requires editing an existing bot source under mql5/ and re-running a "
    "real-tick Strategy Tester grid; this unit owns neither that source nor the tester run. "
    "It is therefore reported as NOT TESTABLE rather than claimed."
)


# -------------------------------------------------------------------------------------- model

@dataclass(frozen=True)
class Trade:
    """One closed trade from a report's Deals table."""

    profit: float
    commission: float
    swap: float
    comment: str

    @property
    def pnl(self) -> float:
        """Profit + Commission + Swap.

        The report's own "Largest profit trade" is net of swap (GoldTrend 2024: Profit 2343.60,
        Swap -157.95, reported largest profit trade 2185.65), so the Profit column alone
        overstates a trade. The net is the only figure comparable with the report's summary.
        """
        return self.profit + self.commission + self.swap

    @property
    def realized(self) -> bool:
        """True when the STRATEGY closed the trade, False when the tester boundary did."""
        return self.comment.strip().lower() != BOUNDARY_COMMENT


@dataclass(frozen=True)
class Report:
    """One per-year Strategy Tester report, parsed."""

    path: str
    grid: str
    bot: str
    year: Optional[int]
    symbol: Optional[str]
    declared_trades: Optional[int]
    trades: Tuple[Trade, ...]

    @property
    def closed_trades(self) -> int:
        return len(self.trades)

    @property
    def realized_pnls(self) -> Tuple[float, ...]:
        return tuple(t.pnl for t in self.trades if t.realized)

    @property
    def carried_pnls(self) -> Tuple[float, ...]:
        return tuple(t.pnl for t in self.trades if not t.realized)

    @property
    def realized_net(self) -> float:
        return sum(self.realized_pnls)

    @property
    def carried_net(self) -> float:
        return sum(self.carried_pnls)

    @property
    def reported_net(self) -> float:
        """Net over every deal — the figure the existing grid runner prints. Kept for audit."""
        return sum(t.pnl for t in self.trades)

    @property
    def concentration_realized(self) -> Optional[float]:
        return concentration_of(self.realized_pnls)

    @property
    def concentration_reported(self) -> Optional[float]:
        return concentration_of(tuple(t.pnl for t in self.trades))

    @property
    def top_winner_is_carried(self) -> bool:
        winners = [t for t in self.trades if t.pnl > 0.0]
        if not winners:
            return False
        return not max(winners, key=lambda t: t.pnl).realized


def concentration_of(pnls: Sequence[float]) -> Optional[float]:
    """Largest single winner's share of gross profit. ``None`` when there is no winner.

    Delegates to the frozen objective's statistic so the gate and the objective cannot drift.
    """
    return _concentration(pnls)


# ------------------------------------------------------------------------------------- parser

def _strip_tags(chunk: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", chunk)).replace("\xa0", " ").strip()


def _num(raw: str) -> float:
    """A report number. MT5 prints thousands with a space ('2 185.65') and swaps as '-0.73'."""
    m = re.search(r"-?\d+(?:\.\d+)?", raw.replace(" ", "").replace("\u2212", "-"))
    return float(m.group(0)) if m else 0.0


def _summary_text(text: str, label: str) -> Optional[str]:
    """The cell AFTER the label's own cell. The label cell is not the value cell."""
    i = text.find(label)
    if i < 0:
        return None
    end = text.find("</td>", i)
    if end < 0:
        return None
    j = text.find("<td", end)
    if j < 0:
        return None
    k = text.find("</td>", j)
    return _strip_tags(text[j:k])


def _bot_year_symbol(path: str, symbol: Optional[str]) -> Tuple[str, Optional[int]]:
    """``Apex_AuditTrail_EURUSD_2024.htm`` -> ``('Apex_AuditTrail', 2024)``."""
    stem = os.path.splitext(os.path.basename(path))[0]
    m = re.search(r"_(\d{4})$", stem)
    year = int(m.group(1)) if m else None
    bot = stem[:m.start()] if m else stem
    if symbol and bot.upper().endswith("_" + symbol.upper()):
        bot = bot[:-(len(symbol) + 1)]
    return bot, year


def parse_report(path: str) -> Report:
    """Parse one UTF-16LE (or UTF-8) MT5 Strategy Tester .htm report."""
    with open(path, "rb") as fh:
        raw = fh.read()
    text = (raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff")
            else raw.decode("utf-8", "replace"))

    symbol = None
    m = re.search(r"Symbol:</td>\s*<td[^>]*>(.*?)</td>", text, re.S)
    if m:
        symbol = _strip_tags(m.group(1)) or None

    declared = None
    raw_count = _summary_text(text, "Total Trades")
    if raw_count is not None:
        m = re.search(r"\d+", raw_count.replace(" ", ""))
        declared = int(m.group(0)) if m else None

    trades: List[Trade] = []
    deals_at = text.find(">Deals<")
    if deals_at >= 0:
        for row in re.findall(r"<tr[^>]*align=right>(.*?)</tr>", text[deals_at:], re.S):
            cells = [_strip_tags(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
            if len(cells) >= 13 and cells[4] == "out":
                trades.append(Trade(_num(cells[10]), _num(cells[8]), _num(cells[9]), cells[12]))

    bot, year = _bot_year_symbol(path, symbol)
    grid = os.path.basename(os.path.dirname(os.path.abspath(path)))
    return Report(path, grid, bot, year, symbol, declared, tuple(trades))


def audit(patterns: Sequence[str]) -> List[Report]:
    """Parse every report matching any glob (sorted, de-duplicated)."""
    seen: Dict[str, Report] = {}
    for pattern in patterns:
        for path in sorted(glob.glob(pattern)):
            if path not in seen:
                seen[path] = parse_report(path)
    return [seen[k] for k in sorted(seen)]


# ------------------------------------------------------------------------------------ verdicts

def cell_verdict(report: Report) -> Dict[str, object]:
    """One (bot, year) cell under the pre-registered rule."""
    net = report.realized_net
    share = report.concentration_realized
    profitable = net > 0.0
    if share is None:
        reason = "no realised winner: concentration NOT MEASURED (refusal, not a pass)"
    elif share >= FREE_SHARE:
        reason = "max realised single-trade share %.3f >= %.2f" % (share, FREE_SHARE)
    else:
        reason = ""
    return {
        "bot": report.bot,
        "year": report.year,
        "declared_trades": report.declared_trades,
        "closed_trades": report.closed_trades,
        "realized_trades": len(report.realized_pnls),
        "carried_trades": len(report.carried_pnls),
        "realized_net": net,
        "carried_net": report.carried_net,
        "reported_net": report.reported_net,
        "share": share,
        "profitable": profitable,
        "passes": profitable and share is not None and share < FREE_SHARE,
        "reason": reason,
    }


def fleet_verdict(reports: Sequence[Report]) -> Dict[str, Dict[str, object]]:
    """The pre-registered gate per bot, over the realised book.

    Years are counted DISTINCT: the corpus holds two overlapping grids (``multi_year`` and
    ``multi_year_filtered``) that both report the same bot for the same year, and counting those
    twice would inflate the denominator the ``>= 4 of 6`` rule is measured against. The extra
    cells are reported as ``duplicate_cells`` rather than silently dropped.

    A bot whose share is NOT MEASURED (no realised winner anywhere) is a REFUSAL: an unmeasured
    statistic is a reason to refuse, not a reason to pass.
    """
    by_bot: Dict[str, List[Report]] = {}
    for r in reports:
        by_bot.setdefault(r.bot, []).append(r)

    out: Dict[str, Dict[str, object]] = {}
    for bot, rs in by_bot.items():
        per_year: Dict[Optional[int], List[Dict[str, object]]] = {}
        for r in rs:
            per_year.setdefault(r.year, []).append(cell_verdict(r))

        distinct_years = sorted(y for y in per_year if y is not None)
        n_years = len(distinct_years)
        duplicate_cells = sum(len(v) for v in per_year.values()) - n_years
        positive_years = len([y for y in distinct_years
                              if any(v["profitable"] for v in per_year[y])])
        shares = [r.concentration_realized for r in rs if r.concentration_realized is not None]
        max_share = max(shares) if shares else None
        unmeasured_years = len([y for y in distinct_years
                                if all(v["share"] is None for v in per_year[y])])

        if n_years < MIN_YEARS:
            gate_reason = "only %d distinct years on file; the rule needs %d" % (n_years, MIN_YEARS)
        elif positive_years < MIN_POSITIVE_YEARS:
            gate_reason = "%d of %d distinct years profitable; the rule needs %d" % (
                positive_years, n_years, MIN_POSITIVE_YEARS)
        elif max_share is None:
            gate_reason = "concentration NOT MEASURED (no realised winner in any year): refusal"
        elif max_share >= FREE_SHARE:
            gate_reason = "max realised single-trade share %.4f >= %.2f" % (max_share, FREE_SHARE)
        else:
            gate_reason = ""
        # Duplicate cells are a corpus note, never a reason to pass or to fail.
        note = ("%d duplicate (bot, year) cells from overlapping grids" % duplicate_cells
                if duplicate_cells else "")
        reason = "; ".join(x for x in (gate_reason, note) if x)

        out[bot] = {
            "bot": bot,
            "grids": sorted({r.grid for r in rs}),
            "years": distinct_years,
            "n_years": n_years,
            "duplicate_cells": duplicate_cells,
            "unmeasured_years": unmeasured_years,
            "positive_years": positive_years,
            "max_share": max_share,
            "passes": gate_reason == "",
            "reason": reason,
        }
    return out


def diagnose(reports: Sequence[Report]) -> Dict[str, object]:
    """The mechanism, counted from the reports."""
    with_winner = [r for r in reports if any(t.pnl > 0.0 for t in r.trades)]
    top_carried = [r for r in with_winner if r.top_winner_is_carried]
    carried_deals = [t for r in reports for t in r.trades if not t.realized]
    carried_winners = [t for t in carried_deals if t.pnl > 0.0]
    realized_winners = [t for r in reports for t in r.trades if t.realized and t.pnl > 0.0]
    return {
        "reports": len(reports),
        "cells_with_a_winner": len(with_winner),
        "cells_whose_top_winner_is_carried": len(top_carried),
        "carried_deals": len(carried_deals),
        "carried_winners": len(carried_winners),
        "realized_winners": len(realized_winners),
        "carried_net_usd": round(sum(t.pnl for t in carried_deals), 2),
        "reported_net_usd": round(sum(r.reported_net for r in reports), 2),
        "realized_net_usd": round(sum(r.realized_net for r in reports), 2),
    }


# ----------------------------------------------------------------------------------------- CLI

_DEFAULT_GLOB = os.path.join(_REPO_ROOT, "docs", "multi_year*", "*.htm")


def _fmt(value: Optional[float], spec: str = "%.4f") -> str:
    return "NOT MEASURED" if value is None else (spec % value)


def _report_text(reports: Sequence[Report]) -> str:
    lines: List[str] = []
    add = lines.append
    add("=" * 104)
    add("MQL5 FLEET CONCENTRATION AUDIT — the 100-percent single-trade defect")
    add("=" * 104)
    add("PRE-REGISTERED RULE (fixed before the numbers below were computed):")
    add("  A (bot, year) cell is PROFITABLE only if its REALISED net > 0. REALISED means the")
    add("  strategy closed the trade ('sl ...'/'tp ...'). A trade MT5 closed with the comment")
    add("  '%s' was closed by the TESTER BOUNDARY and is CARRIED, never profit." % BOUNDARY_COMMENT)
    add("  Concentration is the largest REALISED winner's share of realised gross profit.")
    add("  GATE: >= %d of %d profitable years AND max realised share < %.2f."
        % (MIN_POSITIVE_YEARS, MIN_YEARS, FREE_SHARE))
    add("  An unmeasured share is a REFUSAL, never a pass.")
    add("")
    add("%-22s %-22s %5s %6s %6s %7s %7s %12s %12s %12s %-13s %s"
        % ("BOT", "GRID", "YEAR", "DECL", "CLOSED", "REAL", "CARR", "REALISED$", "CARRIED$",
           "REPORTED$", "SHARE", "VERDICT"))
    for r in sorted(reports, key=lambda r: (r.bot, r.grid, r.year or 0)):
        v = cell_verdict(r)
        add("%-22s %-22s %5s %6s %6d %7d %7d %12.2f %12.2f %12.2f %-13s %s"
            % (r.bot, r.grid, r.year, r.declared_trades, r.closed_trades, len(r.realized_pnls),
               len(r.carried_pnls), v["realized_net"], v["carried_net"], v["reported_net"],
               _fmt(v["share"], "%.4f"), "PASS" if v["passes"] else "reject"))
    add("")

    d = diagnose(reports)
    add("-" * 104)
    add("DIAGNOSIS — the mechanism, counted from the reports")
    add("-" * 104)
    add("  reports parsed .......................... %d" % d["reports"])
    add("  cells with a winner ..................... %d" % d["cells_with_a_winner"])
    add("  ...whose TOP winner is CARRIED .......... %d" % d["cells_whose_top_winner_is_carried"])
    add("  boundary-closed deals ('end of test') ... %d  (winners: %d)"
        % (d["carried_deals"], d["carried_winners"]))
    add("  strategy-closed winners ................. %d" % d["realized_winners"])
    add("  reported net over all deals ............. %.2f USD" % d["reported_net_usd"])
    add("  of which CARRIED (boundary-closed) ...... %.2f USD" % d["carried_net_usd"])
    add("  realised net ............................ %.2f USD" % d["realized_net_usd"])
    add("")

    verdicts = fleet_verdict(reports)
    add("-" * 104)
    add("PRE-REGISTERED GATE — per bot, on the realised book")
    add("-" * 104)
    add("%-22s %5s %8s %11s %-11s %s"
        % ("BOT", "YRS", "POSITIVE", "MAX SHARE", "VERDICT", "REASON"))
    for bot in sorted(verdicts):
        e = verdicts[bot]
        add("%-22s %5d %8d %11s %-11s %s"
            % (bot, e["n_years"], e["positive_years"], _fmt(e["max_share"], "%.4f"),
               "PASS" if e["passes"] else "REJECT", e["reason"] or "-"))
    add("F4 REMEDIATION STATUS: %s" % REMEDIATION_STATUS)
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Diagnose the FX fleet's 100-percent single-trade concentration defect.")
    parser.add_argument("reports", nargs="*", default=None,
                        help="report .htm paths or globs (default: docs/multi_year*/*.htm)")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    args = parser.parse_args(list(argv) if argv is not None else None)

    patterns = args.reports or [_DEFAULT_GLOB]
    reports = audit(patterns)
    if not reports:
        sys.stderr.write("no reports matched: %r\n" % (patterns,))
        return 2
    if args.json:
        payload = {
            "preregistration": {"boundary_comment": BOUNDARY_COMMENT,
                                "free_share": FREE_SHARE, "min_years": MIN_YEARS,
                                "min_positive_years": MIN_POSITIVE_YEARS},
            "remediation_status": REMEDIATION_STATUS,
            "diagnosis": diagnose(reports),
            "cells": [cell_verdict(r) for r in reports],
            "bots": fleet_verdict(reports),
        }
        print(json.dumps(payload, indent=2, sort_keys=True, default=str))
        return 0
    print(_report_text(reports))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
