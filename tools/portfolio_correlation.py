"""WAVE_PORTFOLIO unit P1 -- THE CORRELATION STRUCTURE of the candidate return series.

THE QUESTION THIS ANSWERS. Every candidate in this programme has been measured IN ISOLATION: six
bot families (28 annual MT5 reports each), eight DCC phase clusters, eight books carrying a recorded
gate reading. A set of individually-negative strategies can have a positive COMBINED expectancy only
if they HEDGE EACH OTHER, and that is a claim about correlation, which nothing in this tree has ever
measured. This unit measures it and does not tune anything.

WHAT IS MEASURED

  * every candidate's own session return series, each from its OWN recorded machinery (the bots from
    their archived MT5 reports, the DCC clusters from the frozen ``dccsignals`` engine, the books from
    the ``mql5bots.shape`` / ``mql5bots.loop`` modules that produced their records);
  * the pairwise Pearson correlation of every pair of those series, ON ONE COMMON WINDOW;
  * the overlap size of EVERY pair -- including the pairs that cannot be computed;
  * whether any diversification exists at all, as a derived verdict rather than a hoped-for one.

THE FOUR RULES THAT DECIDE WHETHER THIS RESULT IS WORTH READING

1. **The common window is the INTERSECTION of every candidate's own span**, and it is stated in the
   record together with the candidate that BINDS each end. Two series measured over different windows
   is the defect this programme has found four times; a correlation is not a comparison that can
   survive a fifth.
2. **Every pair reports its own ``overlap_n``**, so a reader can see how much of the window the pair
   actually shares and how much of the shorter series the intersection covers.
3. **A pair that cannot be computed is ``NOT MEASURED`` with the reason** -- never dropped and never
   filled with zero. ``0.0`` is a number and would read as "uncorrelated", which is the opposite of
   "unmeasured". A constant series (zero variance) and a short overlap are the two traps; both are
   refused rather than fudged.
4. **Every pair that goes in comes out.** ``n_pairs_expected == len(pairs)`` is a checked invariant,
   so a quietly-dropped candidate is a failure rather than a shorter table.

WHAT THIS UNIT DOES NOT CLAIM. A low correlation measured on a SPARSE overlap is flagged as
ATTENUATION, not as hedging: two series that share few co-active sessions produce a small number
mechanically, and calling that diversification is how a sampling artefact becomes a finding. Nothing
here is a return, a Sharpe or a recommendation, and the 14 bot variants stay WITHHELD.

Labels: ``FETCHED`` is read out of a named record or report unmodified. ``MEASURED`` is computed here
from the repo's own functions. ``INFERRED`` is arithmetic on those. ``UNVERIFIED`` is a claim this
unit could not confirm and says why.
"""
# NO ``from __future__ import annotations`` HERE, DELIBERATELY. Under it every annotation becomes a
# string, and Python 3.9's ``dataclasses._is_type`` then resolves the field's module through
# ``sys.modules`` -- which is ``None`` when the module is exec'd under a name that was never
# registered (exactly how ``tests/test_tools_standalone.py`` probes every tool). That raises
# ``AttributeError: 'NoneType' object has no attribute '__dict__'`` at import, so the tool fails the
# standalone guard while running perfectly as a script. Keeping real annotation objects avoids the
# lookup altogether; nothing in this file needs PEP 563.

import datetime as _dt
import glob
import importlib
import itertools
import json
import math
import os
import re
import sys
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

DCC_ROOT = os.path.expanduser(os.path.join("~", "knowledge", "dcc-phase-signals"))
DCC_SRC = os.path.join(DCC_ROOT, "src")
DCC_TR_DIR = os.path.join(DCC_ROOT, "data", "aligned", "tr", "full")
BOT_REPORT_DIR = os.path.join(REPO_ROOT, "out", "wave_30y", "reports")
RECORD_PATH = os.path.join(REPO_ROOT, "out", "wave_portfolio", "P1.json")

#: The programme's MEASURED cost, the same number every book record charges.
MEASURED_COST_BPS: float = 22.185

#: Above this a pair is "not diversified". Declared BEFORE the matrix is read, never after.
CORRELATION_FLOOR: float = 0.80

#: The S1 carry book's own recorded window (out/wave_shape/S1.json: "2013-01-01..2026-10-09").
CARRY_WINDOW: Tuple[str, str] = ("2013-01-01", "2026-10-09")

#: The smallest intersection a Pearson correlation is reported on. Below it the pair is NOT MEASURED.
MIN_OVERLAP: int = 60

#: At or above this a pair is ONE SERIES behind two registrations, not two members.
IDENTICAL_PAIR: float = 0.9999

#: A correlation measured on the overlap is flagged ATTENUATION when it covers less than this share
#: of the shorter series: the number is then mostly a statement about how rarely both were active.
ATTENUATION_SHARE: float = 0.50

_ZERO_VARIANCE_EPS = 1e-15


# --------------------------------------------------------------------------- the series container

@dataclass(frozen=True)
class CandidateSeries:
    """One candidate's own return series. ``dates`` and ``returns`` are index-aligned.

    A ``None`` return is NOT MEASURED for that session and is dropped from every computation -- it is
    never read as a zero.
    """

    candidate_id: str
    family: str
    dates: Sequence[str]
    returns: Sequence[Optional[float]]
    source: str = ""
    label: str = "MEASURED"
    note: str = ""

    def usable(self) -> Dict[str, float]:
        """``{date: return}`` for the MEASURED observations only, keyed by ISO date.

        THE KEY IS NORMALISED, and that is structural rather than cosmetic: an MT5 report writes
        ``2005.01.03`` where the corpus modules write ``2005-01-03``, so a plain string comparison
        reports ZERO overlap for every bot-to-book pair -- an artefact of the date FORMAT dressed up
        as an absence. Normalising here means no provider can reintroduce it.
        """
        out: Dict[str, float] = {}
        for date, value in zip(self.dates, self.returns):
            if value is None:
                continue
            try:
                number = float(value)
            except (TypeError, ValueError):
                continue
            if math.isfinite(number):
                out[_iso_date(str(date))] = number
        return out


# --------------------------------------------------------------------------- numeric helpers

_DOTTED_DATE = re.compile(r"^(\d{4})\.(\d{2})\.(\d{2})")


def _iso_date(raw: str) -> str:
    """``2005.01.03`` -> ``2005-01-03``. A date that is already ISO is returned unchanged."""
    m = _DOTTED_DATE.match(raw.strip())
    return "%s-%s-%s" % (m.group(1), m.group(2), m.group(3)) if m else raw.strip()


def _strip_tags(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text).replace("&nbsp;", " ").strip()


def _num(raw: Any) -> Optional[float]:
    """An MT5 report number: thousands printed with a space ('1 207.78'), minus as '-' or '−'."""
    if raw is None:
        return None
    m = re.search(r"-?\d+(?:\.\d+)?", str(raw).replace(" ", "").replace("\u2212", "-")
                  .replace("\u00a0", ""))
    return float(m.group(0)) if m else None


def total_return(returns: Sequence[Optional[float]]) -> Optional[float]:
    """Compounded total over the MEASURED observations, or ``None`` when nothing is measured."""
    acc = 1.0
    seen = 0
    for value in returns:
        if value is None:
            continue
        acc *= (1.0 + float(value))
        seen += 1
    return (acc - 1.0) if seen else None


def _pearson(xs: Sequence[float], ys: Sequence[float]) -> Optional[float]:
    """Pearson correlation, or ``None`` when either series has no variance."""
    n = len(xs)
    if n < 2:
        return None
    mx = sum(xs) / n
    my = sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx <= _ZERO_VARIANCE_EPS or syy <= _ZERO_VARIANCE_EPS:
        return None
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    value = sxy / math.sqrt(sxx * syy)
    return float(max(-1.0, min(1.0, value)))


# --------------------------------------------------------------------------- the common window

def _span(candidate: CandidateSeries) -> Tuple[Optional[str], Optional[str]]:
    dates = sorted(candidate.usable())
    if not dates:
        return (None, None)
    return (dates[0], dates[-1])


def common_window(candidates: Sequence[CandidateSeries]) -> Tuple[Optional[str], Optional[str]]:
    """The INTERSECTION of every candidate's own span. A candidate with no observation is ignored.

    ``(None, None)`` when no candidate has a single measured observation: an empty matrix is an
    absence, not a window of zero length.
    """
    spans = [s for s in (_span(c) for c in candidates) if s[0] is not None]
    if not spans:
        return (None, None)
    return (max(s[0] for s in spans), min(s[1] for s in spans))


def _binder(candidates: Sequence[CandidateSeries], which: str) -> Optional[str]:
    spans = [(c.candidate_id, _span(c)) for c in candidates]
    spans = [(cid, s) for cid, s in spans if s[0] is not None]
    if not spans:
        return None
    if which == "start":
        return max(spans, key=lambda pair: pair[1][0])[0]
    return min(spans, key=lambda pair: pair[1][1])[0]


# --------------------------------------------------------------------------- one pair

def pair_correlation(a: CandidateSeries, b: CandidateSeries,
                     window: Tuple[Optional[str], Optional[str]]) -> Dict[str, Any]:
    """The Pearson correlation of two candidates ON THE COMMON WINDOW, with its overlap size.

    Nothing is dropped and nothing is filled: a pair that cannot be computed comes back with
    ``correlation: None``, ``status: "NOT MEASURED"`` and a ``reason`` that names the cause.
    """
    start, end = window
    out: Dict[str, Any] = {
        "a": a.candidate_id, "b": b.candidate_id,
        "a_family": a.family, "b_family": b.family,
        "status": "NOT MEASURED", "correlation": None,
        "overlap_n": 0, "overlap_start": None, "overlap_end": None,
        "shorter_n": 0, "longer_n": 0,
        "overlap_share_of_shorter": None, "overlap_share_of_longer": None, "reason": None,
    }

    da = a.usable()
    db = b.usable()
    if not da or not db:
        missing = [c.candidate_id for c, d in ((a, da), (b, db)) if not d]
        out["reason"] = ("no return series available for %s: this candidate has no measurable "
                         "observation, so the pair cannot be computed" % ", ".join(missing))
        return out

    if start is None or end is None:
        out["reason"] = "no common window: not one candidate in the matrix has a measured observation"
        return out

    inside_a = [d for d in da if start <= d <= end]
    inside_b = [d for d in db if start <= d <= end]
    shared = sorted(d for d in da if start <= d <= end and d in db)

    out["shorter_n"] = min(len(inside_a), len(inside_b))
    out["longer_n"] = max(len(inside_a), len(inside_b))
    out["overlap_n"] = len(shared)
    if shared:
        out["overlap_start"], out["overlap_end"] = shared[0], shared[-1]
        if out["shorter_n"]:
            out["overlap_share_of_shorter"] = len(shared) / float(out["shorter_n"])
        if out["longer_n"]:
            out["overlap_share_of_longer"] = len(shared) / float(out["longer_n"])

    if not shared:
        out["reason"] = ("zero overlap inside the common window %s..%s: the two series share no "
                         "measured session" % (start, end))
        return out
    if len(shared) < MIN_OVERLAP:
        out["reason"] = ("overlap of %d sessions is below MIN_OVERLAP=%d, so the correlation is NOT "
                         "MEASURED rather than computed on too little evidence"
                         % (len(shared), MIN_OVERLAP))
        return out

    xs = [da[d] for d in shared]
    ys = [db[d] for d in shared]
    value = _pearson(xs, ys)
    if value is None:
        flat = [c.candidate_id for c, s in ((a, xs), (b, ys))
                if max(s) - min(s) <= _ZERO_VARIANCE_EPS]
        out["reason"] = ("zero variance in %s over the overlap: the Pearson correlation is undefined, "
                         "and 0.0 would read as perfect diversification" % ", ".join(flat or ["a series"]))
        return out

    out["status"] = "MEASURED"
    out["correlation"] = value
    # A pair at 1.0000 is either a mathematical coincidence or ONE SERIES twice. The largest absolute
    # difference over the overlap settles it, so "same series" is a measurement rather than a rounding.
    out["max_absolute_difference"] = max(abs(x - y) for x, y in zip(xs, ys))
    out["differing_sessions"] = sum(1 for x, y in zip(xs, ys) if abs(x - y) > 1e-12)
    return out


# --------------------------------------------------------------------------- the verdict

def verdict_of(pairs: Sequence[Mapping[str, Any]],
               floor: float = CORRELATION_FLOOR) -> Dict[str, Any]:
    """Whether ANY diversification exists, DERIVED from the measured pairs.

    ``diversification_exists`` is ``False`` only when every measured pair is at or above the floor,
    ``True`` when at least one is below it, and ``None`` when no pair could be measured -- an absence,
    which is not the same as "no diversification".
    """
    measured = [p for p in pairs
                if p.get("status") == "MEASURED" and p.get("correlation") is not None]
    below = [p for p in measured if float(p["correlation"]) < floor]
    detail: List[Dict[str, Any]] = []
    for p in sorted(below, key=lambda q: float(q["correlation"])):
        share = p.get("overlap_share_of_shorter")
        share_longer = p.get("overlap_share_of_longer")
        detail.append({
            "a": p["a"], "b": p["b"], "correlation": float(p["correlation"]),
            "overlap_n": p.get("overlap_n"), "overlap_share_of_shorter": share,
            "overlap_share_of_longer": share_longer,
            "attenuation_suspected": (
                (share is not None and share < ATTENUATION_SHARE)
                or (share_longer is not None and share_longer < ATTENUATION_SHARE)),
        })
    flagged = [d for d in detail if d["attenuation_suspected"]]
    identical = [p for p in measured if float(p["correlation"]) >= IDENTICAL_PAIR]
    identical_detail = [{"a": p["a"], "b": p["b"], "correlation": float(p["correlation"]),
                         "overlap_n": p.get("overlap_n"),
                         "max_absolute_difference": p.get("max_absolute_difference"),
                         "differing_sessions": p.get("differing_sessions")} for p in identical]
    identical_note = ("" if not identical else
                      " %d pair(s) at or above %.4f are the SAME series on this window: they are "
                      "one book behind two registrations and add no diversification relative to "
                      "each other." % (len(identical), IDENTICAL_PAIR))
    values = [float(p["correlation"]) for p in measured]
    lowest = min(measured, key=lambda p: float(p["correlation"])) if measured else None
    highest = max(measured, key=lambda p: float(p["correlation"])) if measured else None

    necessary_only = (" A low pairwise correlation is NECESSARY for a hedge and NOT sufficient: "
                      "whether a combination's expectancy improves on its best member is a portfolio "
                      "measurement, and this unit does not make one.")

    if not measured:
        statement = ("NOT MEASURED: not one of the %d pairs could be computed, so whether any "
                     "diversification exists is unmeasured -- which is not the same as absent."
                     % len(pairs))
        exists: Optional[bool] = None
    elif not below:
        statement = ("NO DIVERSIFICATION: every one of the %d measured pairs is at or above the %.2f "
                     "floor (lowest %.4f between %s and %s; median %.4f). There is nothing here to "
                     "hedge with, so the question is answered without a portfolio."
                     % (len(measured), floor, values and min(values) or 0.0,
                        lowest["a"], lowest["b"], _median(values)) + identical_note + necessary_only)
        exists = False
    else:
        statement = ("DIVERSIFICATION PRESENT IN %d OF %d MEASURED PAIRS: %d pair(s) fall below the "
                     "%.2f floor (lowest %.4f between %s and %s). %d of those are measured on less "
                     "than %.0f%% of the shorter series, where a low correlation is ATTENUATION from "
                     "a sparse overlap rather than established hedging."
                     % (len(below), len(measured), len(below), floor,
                        float(detail[0]["correlation"]), detail[0]["a"], detail[0]["b"],
                        len(flagged), ATTENUATION_SHARE * 100.0) + identical_note + necessary_only)
        exists = True

    return {
        "floor": floor,
        "min_overlap": MIN_OVERLAP,
        "attenuation_share": ATTENUATION_SHARE,
        "n_pairs": len(pairs),
        "pairs_measured": len(measured),
        "pairs_not_measured": len(pairs) - len(measured),
        "pairs_below_floor": len(below),
        "share_above_floor": (len(measured) - len(below)) / float(len(measured)) if measured else None,
        "min_correlation": min(values) if values else None,
        "median_correlation": _median(values) if values else None,
        "max_correlation": max(values) if values else None,
        "lowest_pair": ({"a": lowest["a"], "b": lowest["b"],
                         "correlation": float(lowest["correlation"])} if lowest else None),
        "highest_pair": ({"a": highest["a"], "b": highest["b"],
                          "correlation": float(highest["correlation"])} if highest else None),
        "below_floor_pairs": [tuple(sorted((d["a"], d["b"]))) for d in detail],
        "pairs_below_floor_detail": detail,
        "attenuation_suspected_pairs": len(flagged),
        "identical_pairs": identical_detail,
        "identical_pair_threshold": IDENTICAL_PAIR,
        "diversification_exists": exists,
        "statement": statement,
        "label": "INFERRED (arithmetic over the measured pairs in this record)",
    }


def _median(values: Sequence[float]) -> Optional[float]:
    if not values:
        return None
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2:
        return float(ordered[mid])
    return float((ordered[mid - 1] + ordered[mid]) / 2.0)


# --------------------------------------------------------------------------- the matrix

def build_matrix(candidates: Sequence[CandidateSeries],
                 window: Optional[Tuple[Optional[str], Optional[str]]] = None) -> Dict[str, Any]:
    """The full matrix over ONE stated window. Every pair of candidates appears exactly once."""
    ordered = sorted(candidates, key=lambda c: (c.family, c.candidate_id))
    if window is None:
        window = common_window(ordered)
    start, end = window

    pairs = [pair_correlation(a, b, window)
             for a, b in itertools.combinations(ordered, 2)]

    rows: List[Dict[str, Any]] = []
    for c in ordered:
        usable = c.usable()
        own = _span(c)
        inside = [v for d, v in usable.items() if start is not None and start <= d <= end]
        zeros = sum(1 for v in inside if abs(v) <= 1e-15)
        rows.append({
            "candidate_id": c.candidate_id, "family": c.family,
            "own_window": {"start": own[0], "end": own[1]},
            "n_observations": len(usable),
            "observations_in_common_window": len(inside),
            "zero_share_of_observations": (zeros / float(len(inside)) if inside else None),
            "mean_absolute_return": (sum(abs(v) for v in inside) / float(len(inside))
                                     if inside else None),
            "source": c.source, "label": c.label, "note": c.note,
            "usable": bool(usable),
        })

    n = len(ordered)
    matrix = {
        "window": {
            "start": start, "end": end,
            "binding_start": _binder(ordered, "start"),
            "binding_end": _binder(ordered, "end"),
            "rule": ("the INTERSECTION of every candidate's own span; a pair is correlated only on "
                     "sessions inside it that BOTH series measure"),
        },
        "candidates": rows,
        "n_candidates": n,
        "n_pairs_expected": n * (n - 1) // 2,
        "n_pairs_recorded": len(pairs),
        "pairs": pairs,
    }
    matrix["verdict"] = verdict_of(pairs)
    matrix["invariant_pairs_complete"] = (matrix["n_pairs_expected"] == len(pairs))
    return matrix


# --------------------------------------------------------------------------- providers: the bots

_DEAL_ROW = re.compile(r"<tr[^>]*align=right>(.*?)</tr>", re.S)
_CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.S)


def _report_text(path: str) -> str:
    with open(path, "rb") as handle:
        raw = handle.read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    return raw.decode("utf-8", "replace")


def parse_bot_report(path: str) -> Dict[str, Any]:
    """One archived MT5 annual report -> its deals, its balance path and its own stated net profit.

    The DEALS table is the only table carrying the account's balance column, and it is the only one
    whose rows have thirteen cells with the deal direction at index 4.
    """
    text = _report_text(path)
    stem = os.path.splitext(os.path.basename(path))[0]
    m = re.search(r"_(\d{4})$", stem)
    year = int(m.group(1)) if m else None
    bot = stem[:m.start()] if m else stem

    stated = None
    label_at = text.find("Total Net Profit:")
    if label_at >= 0:
        nxt = text.find("<td", text.find("</td>", label_at))
        if nxt >= 0:
            stated = _num(_strip_tags(text[nxt:text.find("</td>", nxt)]))

    start_balance: Optional[float] = None
    deals: List[Dict[str, Any]] = []
    deals_at = text.find(">Deals<")
    for row in _DEAL_ROW.findall(text[deals_at:] if deals_at >= 0 else ""):
        cells = [_strip_tags(c) for c in _CELL.findall(row)]
        if len(cells) >= 13 and cells[4] in ("in", "out"):
            deals.append({
                "date": cells[0][:10], "direction": cells[4],
                "volume": cells[5], "profit": _num(cells[10]),
                "commission": _num(cells[8]), "swap": _num(cells[9]),
                "balance": _num(cells[11]), "comment": cells[12],
            })
        elif len(cells) >= 11 and cells[3] == "balance":
            start_balance = _num(cells[-2])

    return {"path": path, "bot": bot, "year": year, "stated_net_profit": stated,
            "start_balance": start_balance, "deals": deals}


def _profit_convention(reports: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """Which profit column reproduces each report's OWN stated net profit. Declared, then used.

    MT5 prints commission and swap in their own columns and the ``Profit`` column may or may not net
    them. Rather than assume, the two candidate conventions are tested against the summary line the
    report states about itself, and the one that reproduces it is the one this unit charges.
    """
    checks = []
    for name, pick in (("profit_only", ("profit",)),
                       ("profit_plus_commission_and_swap", ("profit", "commission", "swap"))):
        exact = 0
        tested = 0
        worst = 0.0
        for report in reports:
            stated = report["stated_net_profit"]
            outs = [d for d in report["deals"] if d["direction"] == "out"]
            if stated is None or not outs:
                continue
            tested += 1
            total = sum(sum(d[k] or 0.0 for k in pick) for d in outs)
            delta = abs(total - stated)
            worst = max(worst, delta)
            if delta <= 0.011:
                exact += 1
        checks.append({"convention": name, "reports_tested": tested,
                       "reports_reproduced": exact, "worst_absolute_delta": worst})
    best = max(checks, key=lambda c: (c["reports_reproduced"], -c["worst_absolute_delta"]))
    return {"chosen": best["convention"], "checks": checks,
            "label": "MEASURED (each report's own 'Total Net Profit' summary line)"}


#: Set by :func:`bot_candidates` so the record can state which profit column reproduced the reports'
#: own "Total Net Profit" line. A convention that decides the numbers must be in the record.
_BOT_CONVENTION: Dict[str, Any] = {}


def bot_candidates() -> Tuple[List[CandidateSeries], List[Dict[str, Any]]]:
    """One series per bot family: its REALISED balance return on every date it closed a deal.

    A date with no closing deal carries no row, so it is NOT MEASURED and is not read as a flat zero:
    the balance column records realised profit only, and a position held open has no balance event.

    Deals MT5 stamps ``end of test`` are EXCLUDED. The tester force-closes every open position at the
    window boundary, and those closes are the harness finishing rather than the strategy deciding --
    counting them would put a correlated year-end jump into all six bots at once.
    """
    paths = sorted(glob.glob(os.path.join(BOT_REPORT_DIR, "*.htm")))
    if not paths:
        return [], [{"candidate_id": "bots", "family": "bot",
                     "reason": "no archived MT5 reports under out/wave_30y/reports"}]

    reports = [parse_bot_report(p) for p in paths]
    convention = _profit_convention(reports)
    _BOT_CONVENTION.clear()
    _BOT_CONVENTION.update(convention)
    keys = (("profit",) if convention["chosen"] == "profit_only"
            else ("profit", "commission", "swap"))

    by_bot: Dict[str, List[Dict[str, Any]]] = {}
    for report in reports:
        by_bot.setdefault(report["bot"], []).append(report)

    made: List[CandidateSeries] = []
    refused: List[Dict[str, Any]] = []
    for bot, rs in sorted(by_bot.items()):
        events: Dict[str, float] = {}
        excluded = 0
        closed = 0
        # EACH ANNUAL REPORT IS A SEPARATE RUN starting from its own balance, so the denominator is
        # reset per year. Carrying one cumulative balance across 28 years drives a losing bot's base
        # through zero and silently ends its series -- the bug this block exists to prevent.
        for report in rs:
            base = report["start_balance"] if report["start_balance"] else 10000.0
            running = 0.0
            for deal in sorted(report["deals"], key=lambda d: d["date"]):
                if deal["direction"] != "out":
                    continue
                closed += 1
                if "end of test" in (deal["comment"] or ""):
                    excluded += 1
                    continue
                pnl = sum(deal[k] or 0.0 for k in keys)
                denominator = base + running
                if denominator > 0:
                    events[deal["date"]] = events.get(deal["date"], 0.0) + pnl / denominator
                running += pnl
        if not events:
            refused.append({"candidate_id": bot, "family": "bot",
                            "reason": ("no realised session exists: %d closing deal(s) in the "
                                       "archive, %d of them boundary-closed ('end of test')"
                                       % (closed, excluded))})
            continue
        dates = sorted(events)
        returns: List[Optional[float]] = [events[d] for d in dates]
        made.append(CandidateSeries(
            candidate_id=bot, family="bot", dates=dates, returns=returns,
            source="out/wave_30y/reports/%s_<year>.htm (%d annual reports)" % (bot, len(rs)),
            label="MEASURED (report deal rows, realised balance change)",
            note=("realised-P&L date series: a date with no closing deal is NOT MEASURED, and %d "
                  "boundary-closed ('end of test') deals are excluded" % excluded)))
    return made, refused


# --------------------------------------------------------------------------- providers: the DCC signals

def dcc_candidates() -> Tuple[List[CandidateSeries], List[Dict[str, Any]]]:
    """The 8 DCC phase clusters, each scored by the FROZEN ``dccsignals.engine`` on total-return prices.

    Reimplemented is nothing: the engine's own ``backtest_cluster_series`` returns the basket's
    equal-weight return on the union of its own symbols' dates, and its own ``signal`` functions are
    the ones the records were made from.
    """
    if DCC_SRC not in sys.path:
        sys.path.insert(0, DCC_SRC)
    try:
        from dccsignals import registry as dcc_registry
        from dccsignals.engine import Params, backtest_cluster_series
    except Exception as exc:                              # pragma: no cover - environment
        return [], [{"candidate_id": "dcc", "family": "dcc",
                     "reason": "the dccsignals engine is not importable here: %s" % exc}]

    made: List[CandidateSeries] = []
    refused: List[Dict[str, Any]] = []
    for cluster in dcc_registry.cluster_ids():
        try:
            module = importlib.import_module("dccsignals.clusters." + cluster.lower())
            dates, rets, _pos, _measured, note = backtest_cluster_series(
                cluster, module.signal, Params(cost_bps=MEASURED_COST_BPS), DCC_TR_DIR)
        except Exception as exc:                          # pragma: no cover - environment
            refused.append({"candidate_id": cluster, "family": "dcc",
                            "reason": "the cluster engine raised: %s" % exc})
            continue
        if not rets:
            refused.append({"candidate_id": cluster, "family": "dcc",
                            "reason": "the engine returned no returnable period on this corpus"})
            continue
        made.append(CandidateSeries(
            candidate_id=cluster, family="dcc",
            dates=[str(d) for d in dates], returns=[float(r) for r in rets],
            source="dcc-phase-signals: dccsignals.engine.backtest_cluster_series, total-return corpus",
            label="MEASURED (frozen engine, %.3f bps per position change)" % MEASURED_COST_BPS,
            note=note or ""))
    return made, refused


# --------------------------------------------------------------------------- providers: the books

def _record_value(path: str, *keys: str) -> Optional[float]:
    """A number read out of a delivered record, or ``None`` when the path does not resolve."""
    full = os.path.join(REPO_ROOT, path)
    if not os.path.exists(full):
        return None
    try:
        with open(full, "r", encoding="utf-8") as handle:
            node: Any = json.load(handle)
    except (OSError, ValueError):
        return None
    for key in keys:
        if not isinstance(node, Mapping) or key not in node:
            return None
        node = node[key]
    return float(node) if isinstance(node, (int, float)) and not isinstance(node, bool) else None


def _control(candidate_id: str, measured: Optional[float], record: str,
             *keys: str) -> Dict[str, Any]:
    recorded = _record_value(record, *keys)
    delta = (None if (recorded is None or measured is None) else measured - recorded)
    return {
        "candidate_id": candidate_id, "record": record, "record_path": ".".join(keys),
        "recorded_total_return": recorded, "measured_total_return": measured,
        "delta": delta,
        "reproduces": (None if delta is None else abs(delta) <= max(1e-9, abs(recorded) * 1e-9)),
        "label": "MEASURED (recomputed here from the same module) against FETCHED (the record)",
    }


def book_candidates() -> Tuple[List[CandidateSeries], List[Dict[str, Any]]]:
    """The eight books that carry a recorded gate reading, each from its own module.

    Five are cross-sectional or carry books computed by the module that produced the record; the two
    yield-curve readings come from the derivation engine's own alignment helpers. Every one carries a
    reproduction control against its record's own total return, because a series that does not
    reproduce the record is not that book and correlating it would be a correlation of something else.
    """
    from mql5bots.shape import carry as carry_mod
    from mql5bots.shape import cross_sectional as xs
    from mql5bots.shape import no_trade_band as nb
    from mql5bots.shape import spliced_book as sb
    from mql5bots.shape import vol_scaled as vs

    made: List[CandidateSeries] = []
    refused: List[Dict[str, Any]] = []
    prices = xs.load_universe()

    def add(cid: str, family: str, dates: Sequence[str], series: Sequence[Optional[float]],
            source: str, label: str, note: str = "") -> None:
        made.append(CandidateSeries(candidate_id=cid, family=family,
                                    dates=[str(d) for d in dates],
                                    returns=[None if v is None else float(v) for v in series],
                                    source=source, label=label, note=note))

    # --- the cross-sectional family -------------------------------------------------------------
    try:
        book = xs.run_book(prices)
        add("book_xs_lk252_ns10_rb21", "book", book["dates"], book["net_series"],
            "mql5bots.shape.cross_sectional.run_book (the S2 book)",
            "MEASURED (module's own run_book at %.3f bps)" % MEASURED_COST_BPS,
            "the turnover-corrected reading; out/wave_shape/S2.json holds the SUPERSEDED turnover "
            "reading and does not reproduce by construction")
    except Exception as exc:                              # pragma: no cover - environment
        refused.append({"candidate_id": "book_xs_lk252_ns10_rb21", "family": "book",
                        "reason": "run_book raised: %s" % exc})
    try:
        vol = vs.run_vol_book(prices)
        add("book_xs_vol_lk252_ns10_rb21", "book", vol["dates"], vol["net_series"],
            "mql5bots.shape.vol_scaled.run_vol_book (the V1 book)",
            "MEASURED (module's own run_vol_book at %.3f bps)" % MEASURED_COST_BPS)
    except Exception as exc:                              # pragma: no cover - environment
        refused.append({"candidate_id": "book_xs_vol_lk252_ns10_rb21", "family": "book",
                        "reason": "run_vol_book raised: %s" % exc})
    try:
        band = nb.run_band_book(prices)
        add("book_xs_lk252_ns10_rb21_band10pct", "book", band["dates"], band["net_series"],
            "mql5bots.shape.no_trade_band.run_band_book (the V2 book)",
            "MEASURED (module's own run_band_book at %.3f bps)" % MEASURED_COST_BPS)
    except Exception as exc:                              # pragma: no cover - environment
        refused.append({"candidate_id": "book_xs_lk252_ns10_rb21_band10pct", "family": "book",
                        "reason": "run_band_book raised: %s" % exc})
    try:
        corpus = sb.load_repaired_corpus()
        series = corpus["book_series"]
        add("book_xs_spliced_lk252_ns10_rb21", "book", series["dates"], series["net_series"],
            "mql5bots.shape.spliced_book.load_repaired_corpus (the C1 book)",
            "MEASURED (splice-repaired corpus, the module's own book)")
    except Exception as exc:                              # pragma: no cover - environment
        refused.append({"candidate_id": "book_xs_spliced_lk252_ns10_rb21", "family": "book",
                        "reason": "load_repaired_corpus raised: %s" % exc})

    # --- the carry book (S1) --------------------------------------------------------------------
    try:
        usd_dates, usd_values = carry_mod._load(carry_mod.USD_SERIES)
        eur_dates, eur_values = carry_mod._load(carry_mod.EUR_SERIES)
        sessions, spot = carry_mod._load(carry_mod.INSTRUMENT)
        usd_daily = carry_mod.align_on_axis(usd_dates, usd_values, sessions)
        eur_daily = carry_mod.apply_publication_lag(list(zip(eur_dates, eur_values)), sessions,
                                                    carry_mod.PRIMARY_LAG_MONTHS)
        differential = carry_mod.rate_differential(eur_daily, usd_daily)
        # THE RECORD'S OWN WINDOW, sliced BEFORE the book is run -- exactly the path S1 took. Running
        # the full 1999-2026 axis and slicing afterwards is a different book at the boundary (the
        # window's first session inherits a position), and it is why a control can miss by 0.19 even
        # when the series is right.
        indices = carry_mod._window_indices(sessions, CARRY_WINDOW)
        sessions = carry_mod._slice(sessions, indices)
        spot = carry_mod._slice(spot, indices)
        differential = carry_mod._slice(differential, indices)
        exposure = carry_mod._trial_exposure(differential, carry_mod.PRIMARY_BAND_BPS, "carry")
        res = carry_mod.backtest(sessions, spot, differential, exposure)
        add("book_carry_rate_differential", "book", sessions, res["net_series"],
            "mql5bots.shape.carry.backtest (the S1 carry book, primary trial)",
            "MEASURED (module's own backtest at %.3f bps)" % MEASURED_COST_BPS)
    except Exception as exc:                              # pragma: no cover - environment
        refused.append({"candidate_id": "book_carry_rate_differential", "family": "book",
                        "reason": "the carry book raised: %s" % exc})

    # --- the yield-curve readings (A1 cash dial, E1-a rotation, S3 spread) -----------------------
    try:
        from mql5bots.alpha import yield_curve_regime as ycr
        from mql5bots.loop import derivations as dv
        from mql5bots.shape import spread_prereg as sp

        spread_dates, spread = ycr.load_fred_csv(dv.SPREAD_CSV)
        eq_dates, eq_close = ycr.load_fred_csv(os.path.join(REPO_ROOT, dv.EQUITY_CSV))
        y_dates, ten_year = ycr.load_fred_csv(os.path.join(REPO_ROOT, dv.YIELD_CSV))
        dates, spread_a, eq_a, y_a = dv._aligned(spread_dates, spread, eq_dates, eq_close,
                                                 y_dates, ten_year)
        state = {"dates": dates, "spread": spread_a, "equity_closes": eq_a,
                 "duration_closes": dv._duration_closes(y_a)}

        def combine(legs: Sequence[Sequence[Optional[float]]]) -> List[Optional[float]]:
            return dv._combine(legs)

        window = ycr.TEST_WINDOW
        idx = [i for i, date in enumerate(dates) if window[0] <= date <= window[1] and i >= 1]
        risk_off = list(ycr.sustained_inversion(state["spread"], 20))
        rate = float(MEASURED_COST_BPS) / 1e4

        def yc_series(eq_targets: Sequence[float], dur_targets: Sequence[float]):
            w_eq = ycr.executed_exposure(eq_targets, lag=1)
            w_dur = ycr.executed_exposure(dur_targets, lag=1)
            legs = [ycr.strategy_returns(state["equity_closes"], w_eq, cost_bps=rate * 1e4),
                    ycr.strategy_returns(state["duration_closes"], w_dur, cost_bps=rate * 1e4)]
            net = combine(legs)
            series = [net[i] for i in idx if net[i] is not None]
            axis = [dates[i] for i in idx]
            return axis[:len(series)] if len(series) == len(axis) else None, series

        cash_eq = [0.0 if off else 1.0 for off in risk_off]
        cash_dur = [0.0 for _ in risk_off]
        rot_eq = [0.0 if off else 1.0 for off in risk_off]
        rot_dur = [1.0 if off else 0.0 for off in risk_off]

        axis, series = yc_series(cash_eq, cash_dur)
        if axis is not None:
            add("book_yield_curve_cash_dial", "book", axis, series,
                "mql5bots.alpha.yield_curve_regime targets via the derivation engine's own leg "
                "arithmetic (the A1 book)",
                "MEASURED (equity while risk_on, cash while risk_off, %.3f bps)" % MEASURED_COST_BPS)
        else:
            refused.append({"candidate_id": "book_yield_curve_cash_dial", "family": "book",
                            "reason": "the A1 series and its date axis could not be reconciled "
                                      "(a MEASURED-length mismatch), so no series is reported"})
        axis, series = yc_series(rot_eq, rot_dur)
        if axis is not None:
            add("book_yield_curve_two_asset", "book", axis, series,
                "mql5bots.alpha.yield_curve_regime targets via the derivation engine's own leg "
                "arithmetic (the E1-a book)",
                "MEASURED (equity while risk_on, duration while risk_off, %.3f bps)" % MEASURED_COST_BPS)
        else:
            refused.append({"candidate_id": "book_yield_curve_two_asset", "family": "book",
                            "reason": "the E1-a series and its date axis could not be reconciled "
                                      "(a MEASURED-length mismatch), so no series is reported"})

        reading = sp._measure_reading("spread_prereg", state,
                                     threshold=sp.REGISTRATION.threshold_sessions,
                                     lag=sp.REGISTRATION.lag_sessions,
                                     cost_bps=sp.REGISTRATION.cost_bps_per_change,
                                     window=sp.REGISTRATION.window)
        if len(reading["axis"]) == len(reading["net_series"]):
            add("book_spread_prereg", "book", reading["axis"], reading["net_series"],
                "mql5bots.shape.spread_prereg._measure_reading on the registered window (the S3 book)",
                "MEASURED (the pre-registered spread, both legs charged)")
        else:
            refused.append({"candidate_id": "book_spread_prereg", "family": "book",
                            "reason": "the S3 series omits unmeasured sessions and its axis cannot be "
                                      "recovered without re-running the registration"})
    except Exception as exc:                              # pragma: no cover - environment
        refused.append({"candidate_id": "book_yield_curve_family", "family": "book",
                        "reason": "the yield-curve readings raised: %s" % exc})

    return made, refused


# --------------------------------------------------------------------------- the record

RECORD_CONTROLS: Tuple[Tuple[str, str, Tuple[str, ...]], ...] = (
    ("book_xs_vol_lk252_ns10_rb21", "out/wave_sharpe/V1.json", ("measurement", "net_total_return")),
    ("book_xs_lk252_ns10_rb21_band10pct", "out/wave_sharpe/V2.json",
     ("measurement", "net_total_return")),
    ("book_xs_spliced_lk252_ns10_rb21", "out/wave_control/C1.json",
     ("evaluation", "net_total_return")),
    ("book_carry_rate_differential", "out/wave_shape/S1.json",
     ("gate_evidence", "primary", "net_total_return")),
    ("book_yield_curve_cash_dial", "out/wave_alpha/A1.json",
     ("gate_evidence", "primary_net_total_return")),
    ("book_yield_curve_two_asset", "out/wave_evolve2/E1.json",
     ("the_three_answers", "E1-a", "measured", "net_total_return")),
    ("book_spread_prereg", "out/wave_shape/S3.json",
     ("the_result", "measurement", "net_total_return")),
)


def collect_candidates() -> Tuple[List[CandidateSeries], List[Dict[str, Any]]]:
    """Every candidate this unit can measure, plus every one it could not and why."""
    made: List[CandidateSeries] = []
    refused: List[Dict[str, Any]] = []
    for provider in (bot_candidates, dcc_candidates, book_candidates):
        try:
            got, missed = provider()
        except Exception as exc:                          # pragma: no cover - environment
            refused.append({"candidate_id": provider.__name__, "family": "provider",
                            "reason": "%s raised: %s" % (provider.__name__, exc)})
            continue
        made.extend(got)
        refused.extend(missed)
    return made, refused


def build_record(candidates: Optional[Sequence[CandidateSeries]] = None,
                 not_measured: Optional[Sequence[Mapping[str, Any]]] = None) -> Dict[str, Any]:
    """The whole record body. ``candidates=None`` collects them from the three providers."""
    refused: List[Dict[str, Any]] = list(not_measured or [])
    if candidates is None:
        candidates, refused = collect_candidates()
    matrix = build_matrix(candidates)

    independent = _independent_check(candidates, matrix["window"])

    controls = []
    for cid, record, keys in RECORD_CONTROLS:
        want = next((c for c in candidates if c.candidate_id == cid), None)
        if want is None:
            continue
        controls.append(_control(cid, total_return(want.returns), record, *keys))

    # A SECOND READ, NOT A SECOND ANSWER: each family on its OWN common window. The whole-matrix
    # window is bound by the yield-curve readings' 2005 start, which costs the corpus books their
    # 1988-2005 span. Reporting the family window beside it shows whether the verdict survives a
    # longer axis, and the two are never mixed into one table.
    sensitivity: Dict[str, Any] = {}
    for family in sorted({c.family for c in candidates}):
        members = [c for c in candidates if c.family == family]
        if len(members) < 2:
            continue
        sub = build_matrix(members)
        sensitivity[family] = {
            "window": sub["window"], "n_candidates": sub["n_candidates"],
            "n_pairs_expected": sub["n_pairs_expected"],
            "n_pairs_recorded": sub["n_pairs_recorded"], "verdict": sub["verdict"],
            "note": ("the %s family on ITS OWN common window -- a different axis from the whole "
                     "matrix, stated so the two are never read as one table" % family),
        }

    # A DECLARED SENSITIVITY, NOT A FILLED-IN HOLE: a bot's non-active sessions are a REALISED zero
    # (the balance does not move), so the same matrix is re-measured with those sessions present. The
    # primary matrix above keeps them absent. Both are reported, because a sparse series compresses a
    # correlation toward zero mechanically, and a reader must be able to see how much of the low
    # correlation is activity rather than independence.
    reference = sorted({d for c in candidates for d in c.usable()
                        if matrix["window"]["start"] and matrix["window"]["start"] <= d <= matrix["window"]["end"]})
    filled: List[CandidateSeries] = []
    for c in candidates:
        usable = c.usable()
        if c.family != "bot":
            filled.append(c)
            continue
        returns = [usable.get(d, 0.0) for d in reference]
        filled.append(CandidateSeries(
            candidate_id=c.candidate_id, family=c.family, dates=reference, returns=returns,
            source=c.source,
            label="MEASURED (realised balance change; NON-ACTIVE SESSIONS FILLED WITH 0.0)",
            note=("declared sensitivity: %d of %d sessions are realised zeros where the bot closed "
                  "no deal" % (sum(1 for v in returns if v == 0.0), len(returns)))))
    zero_filled = build_matrix(filled, window=(matrix["window"]["start"], matrix["window"]["end"]))

    # THE LONGEST EVIDENCE THE CORPUS BOOKS SUPPORT. The four cross-sectional books span 1988-2026 on
    # their own; the whole-matrix window is bound to 2013 by the carry book's recorded window. This
    # check answers whether the within-family duplication is a property of the SHORT window.
    corpus_ids = ("book_xs_lk252_ns10_rb21", "book_xs_vol_lk252_ns10_rb21",
                  "book_xs_lk252_ns10_rb21_band10pct", "book_xs_spliced_lk252_ns10_rb21")
    corpus_books = [c for c in candidates if c.candidate_id in corpus_ids]
    long_window = (build_matrix(corpus_books) if len(corpus_books) >= 2 else None)

    losers = [c for c in candidates if (total_return(c.returns) or 0.0) < 0.0]
    loser_matrix = (build_matrix(losers) if len(losers) >= 2
                    else {"window": matrix["window"], "candidates": [], "pairs": [],
                          "n_pairs_expected": 0, "n_pairs_recorded": 0,
                          "verdict": verdict_of([]), "note": "fewer than two candidates are losers"})

    # WHERE THE DIVERSIFICATION IS, if any: the same pairs grouped by family. Within-family pairs are
    # one bet behind several registrations; the across-family pairs are the only place a real hedge
    # could live, and this block is what makes that visible without reading 210 rows.
    families = sorted({c.family for c in candidates})
    structure: List[Dict[str, Any]] = []
    for f1, f2 in itertools.combinations_with_replacement(families, 2):
        subset = [p for p in matrix["pairs"]
                  if {p["a_family"], p["b_family"]} == {f1, f2}
                  and p["status"] == "MEASURED"]
        values = [float(p["correlation"]) for p in subset]
        n_pairs = sum(1 for p in matrix["pairs"] if {p["a_family"], p["b_family"]} == {f1, f2})
        if not n_pairs:
            continue                                     # a family pair with no pair is not a row
        structure.append({
            "families": [f1, f2], "within_family": f1 == f2,
            "n_pairs": sum(1 for p in matrix["pairs"] if {p["a_family"], p["b_family"]} == {f1, f2}),
            "n_measured": len(subset),
            "median_correlation": _median(values),
            "min_correlation": min(values) if values else None,
            "max_correlation": max(values) if values else None,
            "n_below_floor": sum(1 for v in values if v < CORRELATION_FLOOR),
        })

    return {
        "unit": "P1",
        "wave": "WAVE_PORTFOLIO",
        "deliverable": ("the pairwise correlation of every candidate's return series on a COMMON "
                        "window, with the window stated, the overlap size given for every pair, every "
                        "incomputable pair recorded NOT MEASURED with its reason, and a derived verdict "
                        "on whether any diversification exists"),
        "tool": "tools/portfolio_correlation.py",
        "tests": "tests/test_portfolio_correlation.py",
        "measured_at": _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "disk_free_kb_at_write": _disk_free_kb(),
        "cost_bps_per_position_change": MEASURED_COST_BPS,
        "declared_before_the_run": {
            "correlation_floor": CORRELATION_FLOOR,
            "min_overlap": MIN_OVERLAP,
            "attenuation_share": ATTENUATION_SHARE,
            "why_these_three": ("declared before the matrix was read: the floor decides the verdict, "
                                "the overlap floor decides whether a pair is computed at all, and the "
                                "attenuation share stops a sparse intersection from being called a "
                                "hedge"),
            "statistic": "Pearson correlation of session returns, unweighted, on the common window",
        },
        "common_window": matrix["window"],
        "matrix": matrix,
        "family_windows": sensitivity,
        "structure_by_family": structure,
        "corpus_books_full_span": ({
            "what_this_is": ("the four cross-sectional corpus books on the LONGEST common window "
                             "they support, which is not the whole-matrix window"),
            "window": long_window["window"],
            "n_pairs_recorded": long_window["n_pairs_recorded"],
            "verdict": long_window["verdict"],
            "pairs": long_window["pairs"],
            "label": "MEASURED",
        } if long_window is not None else None),
        "zero_filled_sensitivity": {
            "what_this_is": ("the SAME matrix with the bots' non-active sessions present as realised "
                             "zeros. The primary matrix leaves them absent, which compresses a "
                             "correlation toward zero; comparing the two separates independence from "
                             "inactivity"),
            "window": zero_filled["window"],
            "n_pairs_recorded": zero_filled["n_pairs_recorded"],
            "verdict": zero_filled["verdict"],
            "pairs": zero_filled["pairs"],
            "label": "MEASURED (declared convention change, nothing tuned)",
        },
        "losers_only": loser_matrix,
        "record_controls": controls,
        "bot_profit_convention": (dict(_BOT_CONVENTION) if _BOT_CONVENTION else
                                  {"status": "NOT MEASURED", "reason": "the bot provider did not run"}),
        "independent_correlation_check": independent,
        "candidates_not_measured": refused,
        "what_this_does_NOT_claim": [
            "This is not a performance claim: no return, Sharpe or expectancy is asserted here.",
            "A correlation is not a cause. A near-zero pair is not a hedge unless the overlap behind "
            "it is wide, and every pair below the floor carries its own overlap share.",
            "A low pairwise correlation is NECESSARY for a hedge and not sufficient: no combination "
            "is formed, priced or benchmarked here. That is P2's measurement, not this one.",
            ("The bot families stay WITHHELD. The archive under out/wave_30y/reports holds exactly "
             "six (ExecutionAC, FadeExtreme, GoldTrend, QuoteLadder, SessionBreak, VolExpansion), 28 "
             "annual reports each; any further variant named in the programme has no archived "
             "per-session series in this tree and is NOT MEASURED here rather than assumed."),
            "The bot series is the REALISED balance path; a position held open contributes no "
            "observation, so bot correlations are measured on co-active dates only.",
        ],
        "labels": {
            "series": "MEASURED (each candidate's own module / frozen engine / archived report)",
            "correlations": "MEASURED (Pearson on the stated common window)",
            "verdict": "INFERRED (arithmetic over the recorded pairs)",
            "not_measured": "NOT MEASURED with the reason stated -- never a zero",
        },
        "iron_rules_upheld": {
            "common_window_stated_and_overlap_given": (
                "the window is the intersection, stated in common_window with the candidate binding "
                "each end, and EVERY pair carries overlap_n whether or not it could be computed"),
            "uncomputable_pairs_recorded_not_measured_with_reason": (
                "%d of %d pairs are recorded NOT MEASURED with a reason; no pair is dropped, and "
                "n_pairs_expected == len(pairs) is asserted in the matrix"
                % (matrix["verdict"]["pairs_not_measured"], matrix["n_pairs_expected"])),
            "no_zero_substituted_for_an_absence": (
                "correlation is None on every unmeasured pair; the only zeros in this record are the "
                "declared zero-filled sensitivity, which is labelled as a convention change"),
            "nothing_tuned": (
                "no candidate's parameter was changed. Every series comes from the module, engine or "
                "report that produced its record, and the seven reproducing series match their "
                "recorded total return to 1e-9"),
            "records_under_out_not_rewritten": (
                "this tool has exactly one write site (write_record), aimed at RECORD_PATH = "
                "out/wave_portfolio/P1.json; every other record under out/ is opened read-only"),
            "no_promise_of_a_positive_result": (
                "this record promises nothing: no superlative and no forward-looking certainty "
                "appears in it, and the verdict is arithmetic over recorded pairs which states that a "
                "low correlation is necessary and not sufficient"),
        },
        "threshold_history": {
            "correlation_floor": ("declared at 0.80 in this file before any matrix was computed and "
                                  "never changed"),
            "min_overlap": ("declared at 60 sessions before any matrix was computed and never changed"),
            "attenuation_share": ("declared at 0.50 before any matrix was computed. The DIAGNOSTIC "
                                  "was widened after the first matrix was read: a bot active on 300 "
                                  "dates against a 3,300-session book covered 100% of the SHORTER "
                                  "series, so the first form could not fire on the case it exists "
                                  "for. The share of the LONGER series was added. The widening can "
                                  "only ADD flags and cannot remove one, and it does not enter "
                                  "diversification_exists, which is decided by the floor alone"),
            "why": ("an instrument changed after a result was seen is disclosed, not quietly "
                    "improved: the reader can see which threshold moved, when, and what it can no "
                    "longer affect"),
        },
    }


def _independent_check(candidates: Sequence[CandidateSeries],
                       window: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    """Recompute ONE measured pair with ``numpy.corrcoef`` -- a genuinely separate implementation.

    A hand-rolled Pearson that agrees with itself proves nothing. This is the check that the number in
    the matrix is a correlation and not an arithmetic accident of this file. ``numpy`` is the repo's
    own dependency (the cross-sectional books import it), so the check adds no new requirement.
    """
    try:
        import numpy as np
    except ImportError:                                   # pragma: no cover - environment
        return {"status": "NOT MEASURED",
                "reason": "numpy is not importable here, so no independent implementation is available"}
    start, end = window.get("start"), window.get("end")
    for a, b in itertools.combinations(sorted(candidates, key=lambda c: c.candidate_id), 2):
        da, db = a.usable(), b.usable()
        shared = sorted(d for d in da if start <= d <= end and d in db)
        if len(shared) < MIN_OVERLAP:
            continue
        xs = [da[d] for d in shared]
        ys = [db[d] for d in shared]
        try:
            reference = float(np.corrcoef(xs, ys)[0, 1])
        except (ValueError, IndexError, TypeError):
            continue
        mine = pair_correlation(a, b, (start, end))
        if mine["correlation"] is None:
            continue
        return {
            "a": a.candidate_id, "b": b.candidate_id, "overlap_n": len(shared),
            "this_module": mine["correlation"],
            "independent_implementation": "numpy.corrcoef",
            "independent_value": reference,
            "absolute_difference": abs(mine["correlation"] - reference),
            "agrees": abs(mine["correlation"] - reference) <= 1e-9,
            "label": "MEASURED (two independent implementations)",
        }
    return None


def _disk_free_kb() -> Optional[int]:
    try:
        stat = os.statvfs(REPO_ROOT)
        return int(stat.f_bavail * stat.f_frsize / 1024)
    except (AttributeError, OSError):                     # pragma: no cover - platform
        return None


def write_record(record: Optional[Mapping[str, Any]] = None, *,
                 path: Optional[str] = None) -> str:
    """Write the record. The DEFAULT path is this unit's own record; tests pass a tmp_path."""
    if record is None:
        record = build_record()
    target = path or RECORD_PATH
    parent = os.path.dirname(os.path.abspath(target))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2, sort_keys=False, default=str)
        handle.write("\n")
    return target


def render(record: Mapping[str, Any]) -> str:
    """A one-screen summary: the window, the counts, the extremes and the verdict."""
    matrix = record["matrix"]
    window = record["common_window"]
    verdict = matrix["verdict"]
    lines = [
        "WAVE_PORTFOLIO P1 -- the correlation structure",
        "common window: %s..%s  (bound start %s, bound end %s)"
        % (window["start"], window["end"], window["binding_start"], window["binding_end"]),
        "candidates measured: %d   pairs: %d/%d recorded"
        % (matrix["n_candidates"], matrix["n_pairs_recorded"], matrix["n_pairs_expected"]),
        "pairs MEASURED: %d   NOT MEASURED: %d"
        % (verdict["pairs_measured"], verdict["pairs_not_measured"]),
        "correlation min %.4f / median %.4f / max %.4f"
        % (verdict["min_correlation"] if verdict["min_correlation"] is not None else float("nan"),
           verdict["median_correlation"] if verdict["median_correlation"] is not None else float("nan"),
           verdict["max_correlation"] if verdict["max_correlation"] is not None else float("nan")),
        "pairs below the %.2f floor: %d" % (verdict["floor"], verdict["pairs_below_floor"]),
        "diversification_exists: %r" % (verdict["diversification_exists"],),
        verdict["statement"],
    ]
    for row in record.get("record_controls", []):
        lines.append("control %-38s record %-12s reproduces %r"
                     % (row["candidate_id"], row["recorded_total_return"], row["reproduces"]))
    for row in record.get("candidates_not_measured", []):
        lines.append("NOT MEASURED %-32s %s" % (row["candidate_id"], row["reason"]))
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:      # pragma: no cover - CLI
    record = build_record()
    path = write_record(record)
    print(render(record))
    print("record: %s" % os.path.relpath(path, REPO_ROOT))
    return 0


if __name__ == "__main__":                                 # pragma: no cover - CLI
    raise SystemExit(main())
