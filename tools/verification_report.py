#!/usr/bin/env python3
"""System B — the verification report as a PRODUCT: one command, any bot, an honest report.

WHAT THIS IS
------------
Three waves (WAVE_FIX, WAVE_FIX2, WAVE_FIX3) hardened a measurement instrument. This tool is that
instrument packaged so a stranger can point it at a bot and get the truth back, in one command:

    /usr/bin/python3 tools/verification_report.py BOT.json

``BOT.json`` is a *bot definition* — the bot's measured book, its DEV/TEST windows, its OWN
per-basket cost, and the alternative (buy-and-hold) it could have been spent on instead. The bot is
DATA, never a hard-coded id: the tool runs on a bot it has never seen.

THE REPORT ALWAYS CONTAINS, IN THIS ORDER
-----------------------------------------
1. the REALISED / CARRIED split. MT5's Strategy Tester force-closes every position still open when
   the window ends and writes ``end of test`` on that closing deal; the profit is CARRIED, not
   realised. Across the fleet's 49 archived per-year reports that boundary carry was
   **+16,405.81 USD on a REALISED loss of -19,684.62 USD** — the reported net was carry, not edge.
2. the ATTRIBUTION table: which features separate winners from losers, as AUC. ``None`` means
   NOT MEASURED and is never printed as 0.
3. the COST MODEL charged **PER BASKET** — the bot's own measured mean (the fleet's measured means
   ranged 22.6 to 124 bps by universe), never one programme-wide constant.
4. the OUT-OF-SAMPLE (TEST) result, with its gate.
5. the DECISIVE gate via ``strict_verdict()`` — a rule that loses to buy-and-hold is
   ``loses-to-alternative`` whatever its own P&L says. C3 passed the old gate at +62.14% while
   buy-and-hold returned +1212.48% on the same window and axis.

THE SURFACES THE FLAGS ADD (a bot definition is not always the question)
-----------------------------------------------------------------------
* ``--fleet``       the fleet's realised/carried split, reproduced live.
* ``--long-horizon`` the 30-year per-bot book, with MISSING years printed MISSING.
* ``--dcc``         the DCC long-horizon run WITH its ``PRICE-ONLY`` label.
* ``--evolution``   **the loop's own evolution state**: the failure ledger by cause class, the
                    refusals with their reasons, the lineage edges, the eliminated regions and
                    cells, and the current ``n_trials`` with the deflated-Sharpe bar it implies.
                    The reader is ``tools/evolution_surface.py``; the surface reports what has been
                    TRIED and ELIMINATED, not a result, and it makes no performance claim.

FROZEN CONTRACTS — REUSED, NEVER REBUILT
----------------------------------------
* ``harness/fix_contract.py``         ``ReSpec``, ``strict_verdict``, ``record_alternative_test``,
                                      ``record_baseline_test`` — the contract layer and the gate.
* ``harness/feature_separation.py``   ``separation()`` — the AUC (``None`` = NOT MEASURED).
* ``harness/evaluate.py``             ``concentration()`` — the gate's concentration term.
* ``tools/report_realised.py``        the hardened realised/carried split over MT5 ``.htm`` reports.
* ``tools/mql5_concentration_fix.py`` ``BOUNDARY_COMMENT``, ``parse_report``.

The book arithmetic (window economics, the gate) mirrors the wave's own
``mql5bots.respec.fade_extreme.window_economics`` / ``gate_result``; a test asserts the two agree
exactly on a shared book so they cannot drift.

IRON RULES ENFORCED HERE
------------------------
* ``None`` = NOT MEASURED, never ``0``.
* the cost is the basket's own, and the tool REFUSES to run without one.
* no commercial claim: no customers, revenue, AUM, and never ``outperforms`` / ``faster than`` /
  ``sub-millisecond`` / ``institutional-grade`` as a measured fact.
* the report is useful precisely when the bot FAILS: it says so, and exits non-zero.

Exit codes: 0 = the decisive gate certifies the bot (``fixed``); 3 = not certified (any other
verdict, including ``loses-to-alternative``); 2 = bad input.

Usage:
    /usr/bin/python3 tools/verification_report.py BOT.json
    /usr/bin/python3 tools/verification_report.py BOT.json --json [--out PATH]
    /usr/bin/python3 tools/verification_report.py --example     # a runnable example definition
    /usr/bin/python3 tools/verification_report.py --fleet       # the fleet's realised/carried split
    /usr/bin/python3 tools/verification_report.py --evolution   # the loop's own evolution state
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import sys
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

# Make the repo importable when this file is run directly (``python tools/verification_report.py``),
# not only under pytest. Running a script puts the SCRIPT's directory (tools/) on sys.path[0] — NOT
# the repo root — so without this bootstrap the ``harness`` / ``mql5bots`` imports below die the
# moment PYTHONPATH is unset. conftest.py does the same for tests; this is idempotent with it.
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (os.path.join(_ROOT, "src"), _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# --- the three frozen contracts this product is built on (reused, never rebuilt) -----------------
from harness.evaluate import concentration              # noqa: E402  frozen: the gate's term
from harness.feature_separation import separation       # noqa: E402  frozen: AUC, None = NOT MEASURED
from harness.fix_contract import ReSpec                 # noqa: E402  frozen: strict_verdict lives here

# --- the hardened realised/carried split and the boundary marker (reused, never rebuilt) ---------
from tools.mql5_concentration_fix import (BOUNDARY_COMMENT,  # noqa: E402
                                          MIN_POSITIVE_YEARS, MIN_YEARS, parse_report)
from tools.report_realised import realised_split         # noqa: E402  the hardened split

# --- the evolution surface: the loop's OWN state, in the form this report can carry --------------
# The reader lives in ``tools/evolution_surface.py`` (one module, reused, never rebuilt here). This
# module is the ONE report; the evolution surface is a SECTION of it, wired as a flag exactly like
# ``--long-horizon`` / ``--dcc``. A second reporting mechanism for the same report is a defect this
# repo has already been bitten by, so nothing below re-derives what that module derives.
from tools.evolution_surface import (build_evolution_state,  # noqa: E402
                                     render_evolution)

NOT_MEASURED = "NOT MEASURED"

#: The gate the wave scores against: >= 4 of 6 years positive, concentration < 1.0, net > 0.
#: Imported from the frozen gate constants rather than re-typed, so the two cannot drift.
GATE_YEARS = MIN_YEARS
GATE_POSITIVE = MIN_POSITIVE_YEARS

#: The fleet's measured realised/carried case — the defect section 1 exists to expose.
#: Source: ``tools/report_realised.py`` + ``tests/test_report_realised.py`` over the 49 archived
#: real-tick per-year reports under ``docs/multi_year*/``. CITED here (this unit did not re-derive
#: them); ``--fleet`` reproduces them live.
FLEET_CARRIED_NET = 16405.81
FLEET_REALISED_NET = -19684.62
FLEET_REFERENCE_SOURCE = ("tools/report_realised.py over docs/multi_year*/*.htm "
                          "(49 archived real-tick per-year reports)")

#: The measured per-basket cost means across the DCC universes — the range a stranger picks THEIR
#: basket's mean from. Source: ``docs/WAVE_FIX2_BRIEF.md`` §3 ("22.6 / 26.5 / 28.1 / 30.3 / 47 /
#: 54-124 bps depending on the universe. Charge the basket's own measured mean, not the programme
#: constant."). CITED; the CHARGED value always comes from the bot definition, never this table.
BASKET_COST_REFERENCE_BPS = (22.6, 26.5, 28.1, 30.3, 47.0, 124.0)
BASKET_COST_REFERENCE_SOURCE = "docs/WAVE_FIX2_BRIEF.md §3"

#: The five sections every report must carry, in order. A test pins this.
REQUIRED_SECTIONS = (
    "realised_carried_split",
    "attribution",
    "cost_model",
    "out_of_sample_result",
    "decisive_gate",
)

DISCLOSURE = (
    "No window in this programme is virgin. DEV and TEST were both read by earlier waves, and for "
    "some clusters the lever was chosen ON the test window. The protocol is a DISCIPLINE (freeze "
    "the rule before reading the test window), not a claim of uncontaminated out-of-sample data."
)

EVIDENCE_BOUNDARY = (
    "MEASURED HERE: the realised/carried split of the bot's own book, the per-feature separation "
    "of winners from losers, the per-basket cost overlay, the DEV/TEST gate, and the decisive "
    "strict_verdict(). NOT MEASURED HERE: no EA is run, no Strategy Tester grid is started, no "
    "market data is fetched and no trade is placed. The book is read from the bot definition (an "
    "inline trade list, or archived MT5 .htm reports). No commercial claim is made: this tool "
    "reports a measurement, including a failing one."
)


# ================================================================ the bot's book (data model)


@dataclass
class Trade:
    """One closed trade. Duck-types ``mql5bots.respec.fade_extreme.Trade`` so the wave's frozen
    book arithmetic applies unchanged: it exposes ``pnl``, ``realised``, ``year`` and
    ``notional_usd``.

    ``profit``/``commission``/``swap`` are the report's own three columns; ``pnl`` is their sum,
    the net the report's summary uses. ``None`` is NOT MEASURED, never 0.
    """

    year: Optional[int]
    side: str
    lots: float
    profit: float
    commission: float
    swap: float
    comment: str
    entry_time: Optional[str] = None
    entry_price: Optional[float] = None
    exit_time: Optional[str] = None
    exit_price: Optional[float] = None
    stop_price: Optional[float] = None
    take_price: Optional[float] = None
    contract_size: float = 1.0
    features: Dict[str, Any] = field(default_factory=dict)
    #: The bot a report-sourced trade belongs to (``None`` for an inline book). Lets the archived
    #: 30-year corpus be read bot-by-bot from one glob.
    bot: Optional[str] = None

    @property
    def pnl(self) -> float:
        return self.profit + self.commission + self.swap

    @property
    def carried(self) -> bool:
        """True when the TESTER closed this trade at the window boundary (never a strategy exit)."""
        return self.comment.strip().lower() == BOUNDARY_COMMENT

    @property
    def realised(self) -> bool:
        return not self.carried

    @property
    def notional_usd(self) -> Optional[float]:
        """Traded notional in USD: lots x contract size x entry price. None when the entry is
        unknown — NOT MEASURED, so the cost cannot be charged either (never charged as 0)."""
        if self.entry_price is None:
            return None
        return self.lots * self.contract_size * self.entry_price


def _num(value: Any) -> Optional[float]:
    """A JSON number -> float, or None. ``None``/absent stays NOT MEASURED, never 0.0."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("a boolean is not a number")
    return float(value)


def _trade_from_dict(raw: Dict[str, Any], contract_size: float) -> Trade:
    """One trade dict -> a ``Trade``. Missing numeric fields default to 0.0 (the report's own
    convention for an absent commission/swap); a missing ENTRY PRICE stays None so the cost is
    refused rather than charged as zero."""
    features = raw.get("features") or {}
    if not isinstance(features, dict):
        raise ValueError("trade 'features' must be an object mapping feature name -> value")
    return Trade(
        year=int(raw["year"]) if raw.get("year") is not None else None,
        side=str(raw.get("side", "")),
        lots=float(raw.get("lots", 0.0)),
        profit=float(raw.get("profit", 0.0)),
        commission=float(raw.get("commission", 0.0)),
        swap=float(raw.get("swap", 0.0)),
        comment=str(raw.get("comment", "")),
        entry_time=raw.get("entry_time"),
        entry_price=_num(raw.get("entry_price")),
        exit_time=raw.get("exit_time"),
        exit_price=_num(raw.get("exit_price")),
        stop_price=_num(raw.get("stop_price")),
        take_price=_num(raw.get("take_price")),
        contract_size=contract_size,
        features=dict(features),
    )


def _book_from_reports(pattern: str, contract_size: float) -> List[Trade]:
    """Every archived MT5 ``.htm`` report matching ``pattern`` -> a book of trades.

    The exit deals and their realised/carried classification come from the FROZEN parser; the
    boundary marker is the frozen ``BOUNDARY_COMMENT``. An ``.htm`` Deals table carries no entry
    bar, so ``entry_price`` is None: the cost is then NOT MEASURED for these trades, never 0.
    """
    trades: List[Trade] = []
    for path in sorted(glob.glob(pattern)):
        report = parse_report(path)
        for t in report.trades:
            trades.append(Trade(year=report.year, side="", lots=0.0, profit=t.profit,
                                commission=t.commission, swap=t.swap, comment=t.comment,
                                contract_size=contract_size, bot=report.bot))
    return trades


def load_book(definition: Dict[str, Any]) -> Tuple[List[Trade], str]:
    """The bot's book from the definition. Returns ``(trades, source)``.

    Two sources, both the bot's OWN evidence:
      * ``trades``       — an inline book (a JSON list of deals): the generic, fully-featured path.
      * ``reports_glob`` — archived MT5 Strategy Tester ``.htm`` reports: the real fleet path.
    Exactly one must be present; ambiguity is refused rather than guessed.
    """
    contract_size = float(definition.get("contract_size", 1.0))
    has_inline = "trades" in definition and definition["trades"] is not None
    has_reports = bool(definition.get("reports_glob"))
    if has_inline and has_reports:
        raise ValueError("the definition sets BOTH 'trades' and 'reports_glob'; pick one source")
    if has_inline:
        raw = definition["trades"]
        if not isinstance(raw, list):
            raise ValueError("'trades' must be a list of deal objects")
        return [_trade_from_dict(d, contract_size) for d in raw], "inline_book"
    if has_reports:
        return _book_from_reports(str(definition["reports_glob"]), contract_size), "mt5_reports"
    raise ValueError("the definition carries no book: set 'trades' or 'reports_glob'")


# ================================================================ the book arithmetic
#
# MIRRORS ``mql5bots.respec.fade_extreme.window_economics`` / ``gate_result`` exactly (same rule,
# same frozen ``concentration``); a test asserts the two agree on a shared book so they cannot
# drift. The ONLY divergence is ``start_equity``, which this product takes from the definition
# instead of the wave's hard-coded 10 000 — so a bot run on another deposit is scored correctly.


def cost_usd(t: Trade, bps: float, round_trip: bool = True) -> Optional[float]:
    """The measured cost model charged to one trade, in USD of traded notional.

    The model returns cost in bps of traded notional PER position change; an open and a close are
    two changes, so a round trip charges ``2 * bps``. ``None`` when the notional is unknown.
    """
    notional = t.notional_usd
    if notional is None:
        return None
    return notional * (bps / 10_000.0) * (2.0 if round_trip else 1.0)


def in_window(t: Trade, window: Tuple[str, str]) -> bool:
    """ISO date bounds against the trade's entry (falling back to its exit, then its year)."""
    stamp = t.entry_time or t.exit_time
    if stamp:
        return window[0] <= str(stamp).strip()[:10].replace(".", "-") <= window[1]
    if t.year is None:
        return False
    return int(window[0][:4]) <= t.year <= int(window[1][:4])


def economics(trades: Sequence[Trade], window: Tuple[str, str], bps: float, start_equity: float,
              round_trip: bool = True, realised_only: bool = True) -> Dict[str, Any]:
    """One window's book: counts, gross, cost, net after cost, per-year split and concentration.

    ``realised_only`` drops boundary-carried deals — the measurement fix the brief demands. A cost
    that cannot be computed (unknown entry) is None and is EXCLUDED from the net, with the count
    reported, rather than being charged as 0.0.
    """
    book = [t for t in trades if in_window(t, window)]
    if realised_only:
        book = [t for t in book if t.realised]
    gross = sum(t.pnl for t in book)
    costs = [cost_usd(t, bps, round_trip) for t in book]
    unpriceable = sum(1 for c in costs if c is None)
    total_cost = sum(c for c in costs if c is not None)
    net = gross - total_cost
    per_year: Dict[int, Dict[str, float]] = {}
    pnls: List[float] = []
    for t, c in zip(book, costs):
        n = t.pnl - (c if c is not None else 0.0)
        pnls.append(n)
        b = per_year.setdefault(t.year, {"trades": 0.0, "wins": 0.0, "net": 0.0})
        b["trades"] += 1.0
        b["wins"] += 1.0 if n > 0.0 else 0.0
        b["net"] += n
    years = sorted(per_year)
    positive_years = sum(1 for y in years if per_year[y]["net"] > 0.0)
    need = int(math.ceil(len(years) * (GATE_POSITIVE / float(GATE_YEARS)))) if years else 0
    conc = concentration(pnls) if pnls else None
    measurable = len(book) > 0
    return {
        "window": list(window),
        "trades": len(book),
        "measurable": measurable,
        "gross": gross,
        "cost": total_cost,
        "cost_unpriceable": unpriceable,
        "net": net,
        "total_return": (net / start_equity) if (measurable and start_equity > 0) else None,
        "years": years,
        "positive_years": positive_years,
        "years_required": need,
        "per_year": {y: {"trades": int(v["trades"]), "wins": int(v["wins"]), "net": v["net"]}
                     for y, v in per_year.items()},
        "concentration": conc,
        "hit_rate": (sum(1 for t in book if t.pnl > 0.0) / len(book)) if book else None,
        "cost_bps": bps,
        "round_trip": round_trip,
    }


def gate(econ: Dict[str, Any]) -> Dict[str, Any]:
    """The brief's gate, DERIVED from one window's measurements. Failing any one is not passing."""
    years_ok = econ["positive_years"] >= econ["years_required"] and econ["years_required"] > 0
    conc = econ["concentration"]
    conc_ok = conc is not None and conc < 1.0
    net_ok = econ["net"] > 0.0
    passed: Optional[bool] = bool(years_ok and conc_ok and net_ok) if econ["measurable"] else None
    return {"years_ok": bool(years_ok), "concentration_ok": bool(conc_ok), "net_ok": bool(net_ok),
            "gate_passed": passed}


def attribute(trades: Sequence[Trade], window: Tuple[str, str]) -> Dict[str, Any]:
    """The measured separation of winners from losers on ``window``, via the FROZEN separation().

    Uses the REALISED book (boundary carry is not a trade outcome) and the report's own net
    (``pnl``) as the outcome. ``auc is None`` = NOT MEASURED.
    """
    pairs = [(t, t.features) for t in trades if in_window(t, window) and t.realised]
    feats = [f for _, f in pairs]
    wins = [t.pnl > 0.0 for t, _ in pairs]
    report = separation(feats, wins)
    ranked = report.ranked()
    sep = {k: s.auc for k, s in ranked}
    return {
        "window": list(window),
        "n": len(feats),
        "n_win": sum(1 for w in wins if w),
        "n_loss": sum(1 for w in wins if not w),
        "separation": sep,
        "counts": {k: {"n_win": s.n_win, "n_loss": s.n_loss} for k, s in ranked},
        "ranked": [[k, s.auc, s.n_win, s.n_loss] for k, s in ranked],
        "separating": [k for k, s in ranked
                       if s.auc is not None and abs(s.auc - 0.5) >= 0.10],
    }


def realised_carried_split(trades: Sequence[Trade]) -> Dict[str, Any]:
    """The REALISED / CARRIED split of the bot's own book, per year and in total.

    MEASURED RULE: a deal the strategy closed is REALISED; a deal the TESTER boundary closed
    (``end of test``) is CARRIED and is never counted as profit. ``reported = realised + carried``.
    """
    per_year: Dict[Optional[int], Dict[str, Any]] = {}
    for t in trades:
        b = per_year.setdefault(t.year, {"closed": 0, "realised": 0, "carried": 0,
                                         "reported_net": 0.0, "carried_net": 0.0,
                                         "realised_net": 0.0, "realised_wins": 0})
        b["closed"] += 1
        b["reported_net"] += t.pnl
        if t.realised:
            b["realised"] += 1
            b["realised_net"] += t.pnl
            b["realised_wins"] += 1 if t.pnl > 0.0 else 0
        else:
            b["carried"] += 1
            b["carried_net"] += t.pnl
    rows = []
    tot = {"closed": 0, "realised": 0, "carried": 0, "reported_net": 0.0,
           "carried_net": 0.0, "realised_net": 0.0, "realised_wins": 0}
    for y in sorted(per_year, key=lambda x: (x is None, x)):
        row = {"year": y}
        row.update(per_year[y])
        rows.append(row)
        for k in tot:
            tot[k] += per_year[y][k]
    reported = tot["reported_net"]
    ratio = (abs(tot["carried_net"]) / abs(reported)) if reported != 0.0 else None
    return {
        "per_year": rows,
        "totals": tot,
        "carried_to_reported_ratio": ratio,
        "fleet_reference": {
            "carried_net_usd": FLEET_CARRIED_NET,
            "realised_net_usd": FLEET_REALISED_NET,
            "source": FLEET_REFERENCE_SOURCE,
            "note": ("the fleet's reported profit was +16,405.81 of CARRY on a -19,684.62 REALISED "
                     "loss: the headline was the boundary close, not edge. Run --fleet to reproduce."),
        },
    }


# ================================================================ the 30-year (long-horizon) book
#
# WHY THIS SECTION EXISTS: the instrument shipped able to read archived MT5 ``.htm`` reports (the
# ``reports_glob`` mechanism) but NOTHING pointed it at the 30-year evidence under ``out/wave_30y/``
# — so the product certified a book it could not see. This section wires that evidence in: the
# per-bot record (``Y1.json``), the archived per-year reports (``reports/*.htm``), and the DCC
# record's label. The test that drove this (``tests/test_verification_30y.py``) was written first
# and run RED as an assertion failure before these bodies existed.

#: The per-bot long-horizon record — every number plus the command behind it.
WAVE_30Y_RECORD = os.path.join(_ROOT, "out", "wave_30y", "Y1.json")
#: The archived per-year MT5 Strategy Tester reports the record was folded from.
WAVE_30Y_REPORTS_GLOB = os.path.join(_ROOT, "out", "wave_30y", "reports", "*.htm")

#: The feed every 30-year number was measured on. Stated, never implied.
LONG_HORIZON_FEED = "MT5 Strategy Tester Model=1 (1-minute OHLC, bar-modelled) -- NOT a tick feed"

#: A year in one of these states carries NO measured P&L. NOT MEASURED (or MISSING), never 0.0.
NOT_MEASURED_STATUSES = ("NO REPORT", "NOT MEASURED", "MEASURED_NO_TRADES", "BARS_ZERO")

MISSING = "MISSING"


def _normalize_bot_id(bot: str, known: Sequence[str]) -> str:
    """A report's bot id -> the record's bot id. The gold 1999-2003 reports carry no trades and are
    headed ``Apex_GoldTrend_XAUUSD``; both spellings name the same bot."""
    if bot in known:
        return bot
    for k in known:
        if bot.startswith(k + "_"):
            return k
    return bot


def load_long_horizon(record_path: str) -> Dict[str, Any]:
    """The 30-year book from a per-bot record (``out/wave_30y/Y1.json``).

    Returns ``{"record", "wave", "unit", "feed", "iron_rule", "bots": {bot_id: book}}``.

    IRON RULE ENFORCED HERE: a year with 0 trades, or a ``NO REPORT`` / ``bars=0`` year, has NO
    measured P&L — its net is ``None`` (NOT MEASURED), never ``0.0``. A bot whose whole book is an
    empty book has ``net = None`` even when the record's own summary spells it ``0.0``: 0 trades is
    an EMPTY BOOK, not a P&L.
    """
    with open(record_path, "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    bots: Dict[str, Any] = {}
    for bot_id, b in (raw.get("bots") or {}).items():
        measured_years = [int(y) for y in (b.get("measured_years") or [])]
        missing_years = [int(y) for y in (b.get("missing_years") or [])]
        per_year: Dict[int, Dict[str, Any]] = {}
        not_measured_years: List[int] = []
        for y, row in (b.get("per_year") or {}).items():
            year = int(y)
            status = str(row.get("status") or "")
            trades = int(row.get("trades") or 0)
            bars = _num(row.get("bars"))
            measured = ((status == "MEASURED") and (status not in NOT_MEASURED_STATUSES)
                        and trades > 0)
            if not measured:
                not_measured_years.append(year)
            per_year[year] = {
                "year": year, "status": status, "trades": trades, "bars": bars,
                # None = NOT MEASURED. A 0-trade year is never a 0.00 result.
                "net": _num(row.get("net_profit")) if measured else None,
                "measured": measured, "report": row.get("report"),
            }
        totals = b.get("totals") or {}
        net = _num(totals.get("net_profit_sum_over_measured_years"))
        net_measured = bool(net is not None and any(v["measured"] for v in per_year.values()))
        if not net_measured:
            net = None                       # an empty book is NOT MEASURED, never 0.0
        trades = int(totals.get("trades_sum_over_measured_years") or 0)
        perf = str(totals.get("performance") or "")
        if net_measured:
            reason: Optional[str] = None
        elif "NOT MEASURED" in perf.upper():
            reason = perf
        else:
            reason = ("the EA opened %d trades in all %d measured years: an EMPTY BOOK, not a P&L"
                      % (trades, len(measured_years)))
        bots[bot_id] = {
            "bot_id": bot_id,
            "symbol": b.get("symbol"),
            "period": b.get("period"),
            "first_served_year": b.get("first_served_year"),
            "last_served_year": b.get("last_served_year"),
            "measured_years": measured_years,
            "missing_years": missing_years,
            "measured_year_count": len(measured_years),
            "per_year": per_year,
            "net": net,
            "net_measured": net_measured,
            "trades": trades,
            "positive_years": int(totals.get("positive_years") or 0),
            "not_measured_years": sorted(not_measured_years),
            "not_measured_reason": reason,
            "totals": dict(totals),
        }
    return {"record": str(record_path), "unit": raw.get("unit"), "wave": raw.get("wave"),
            "feed": raw.get("feed"), "iron_rule": raw.get("iron_rule"), "bots": bots}


def long_horizon_summary(book: Dict[str, Any]) -> Dict[str, Any]:
    """The per-bot summary of a long-horizon book.

    THE DENOMINATOR IS THE MEASURED YEARS, NEVER THE CALENDAR SPAN. ``Apex_GoldTrend`` is measured
    over 23 years (XAUUSD history begins 2004) though the span 1999-2026 is 28: its ratio is
    ``11/23``, and its 5 MISSING years are reported MISSING, never as losses.
    """
    rows: List[Dict[str, Any]] = []
    for bot_id in sorted(book["bots"]):
        b = book["bots"][bot_id]
        measured = [int(y) for y in b["measured_years"]]
        per = b["per_year"]
        positive = 0
        negative = 0
        for y in measured:
            row = per.get(y)
            if not (row and row["measured"]):
                continue
            if (row["net"] or 0.0) > 0.0:
                positive += 1
            else:
                negative += 1
        n = len(measured)
        rows.append({
            "bot_id": bot_id, "symbol": b["symbol"], "period": b["period"],
            "measured_year_count": n,
            "measured_years": measured,
            "missing_years": list(b["missing_years"]),
            "missing_year_count": len(b["missing_years"]),
            "positive_years": positive,
            "negative_years": negative,
            "positive_year_ratio": ("%d/%d" % (positive, n)) if n else None,
            "trades": b["trades"],
            "net": b["net"],
            "net_measured": b["net_measured"],
            "not_measured_reason": b["not_measured_reason"],
        })
    return {
        "rows": rows,
        "by_id": {r["bot_id"]: r for r in rows},
        "measured_year_denominator": True,
        "note": ("the ratio's denominator is the MEASURED year count, never the calendar span; a "
                 "MISSING year is absence of data, never a loss, and an empty book is NOT "
                 "MEASURED, never 0"),
    }


def reconcile_long_horizon(book: Dict[str, Any],
                           glob_pattern: Optional[str] = None) -> Dict[str, Any]:
    """Cross-check the archived per-year ``.htm`` corpus against the record.

    For every bot: the years the corpus actually carries, the years the RECORD measures but the
    corpus does not carry (``years_without_report`` — MISSING, never a 0.0), the years the corpus
    carries with 0 declared trades (an EMPTY BOOK, never 0.00), and whether the corpus net equals
    the record net. ``None`` reconciles only against ``None``: an empty book is never matched to a
    fabricated ``0.00``.
    """
    pattern = glob_pattern or WAVE_30Y_REPORTS_GLOB
    known = list(book["bots"])
    found: Dict[str, Dict[str, Any]] = {}
    for path in sorted(glob.glob(pattern)):
        report = parse_report(path)
        bot = _normalize_bot_id(str(report.bot or ""), known)
        d = found.setdefault(bot, {"paths": 0, "with_trades": [], "zero_trades": [],
                                   "declared": 0, "reported_net": 0.0})
        d["paths"] += 1
        declared = int(report.declared_trades or 0)
        d["declared"] += declared
        d["reported_net"] += float(report.reported_net or 0.0)
        if declared > 0:
            d["with_trades"].append(report.year)
        else:
            d["zero_trades"].append(report.year)
    out: Dict[str, Any] = {}
    for bot_id in sorted(known):
        b = book["bots"][bot_id]
        d = found.get(bot_id) or {"paths": 0, "with_trades": [], "zero_trades": [],
                                  "declared": 0, "reported_net": 0.0}
        present = sorted(y for y in d["with_trades"] if y is not None)
        zero = sorted(y for y in d["zero_trades"] if y is not None)
        without = sorted(set(b["measured_years"]) - set(present) - set(zero))
        empty_book = d["declared"] == 0
        reports_net: Optional[float] = None if empty_book else d["reported_net"]
        record_net: Optional[float] = b["net"]
        if record_net is None and reports_net is None:
            reconciled, note = True, "both NOT MEASURED (empty book)"
        elif record_net is None or reports_net is None:
            reconciled, note = False, "one side is NOT MEASURED and the other carries a number"
        else:
            reconciled = abs(record_net - reports_net) < 0.01
            note = "" if reconciled else "the corpus net and the record net disagree"
        out[bot_id] = {
            "bot_id": bot_id, "symbol": b["symbol"],
            "reports_in_corpus": d["paths"],
            "reports_present": len(present),
            "reports_present_years": present,
            "zero_trade_report_years": zero,
            "years_without_report": without,
            "record_measured_year_count": b["measured_year_count"],
            "record_net": record_net,
            "reports_net": reports_net,
            "reports_empty_book": empty_book,
            "reconciled": reconciled,
            "note": note,
        }
    return {"glob": pattern, "bots": out,
            "all_reconciled": all(v["reconciled"] for v in out.values())}


def dcc_long_horizon(record_path: str) -> Dict[str, Any]:
    """The DCC long-horizon run (``out/wave_30y/Y2.json``) WITH its label.

    IRON RULE: the record says ``labelling.variant = "PRICE-ONLY"`` — the 8 engines read only daily
    OHLCV. Anything reporting this run must carry that label; presenting it as filing-driven is a
    fabrication. A record that declares no label is REFUSED, not reported.
    """
    with open(record_path, "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    labelling = raw.get("labelling") or {}
    variant = labelling.get("variant")
    if not variant or not str(variant).strip():
        raise ValueError(
            "the DCC record declares no 'labelling.variant'. The run's label is part of the "
            "measurement: without it the run must not be reported, because a price-only run "
            "presented as filing-driven is a fabrication.")
    label = str(variant).strip()
    table = raw.get("common_window_table") or raw.get("own_window_table") or {}
    clusters: Dict[str, Any] = {}
    for name in sorted(table):
        ir = (table[name] or {}).get("ir") or {}
        clusters[name] = {"ir": {k: dict(v) for k, v in ir.items()}}
    return {
        "run": "DCC phase signals -- 8 clusters",
        "record": str(record_path),
        "repo": raw.get("repo"),
        "unit": raw.get("unit"),
        "label": label,
        "price_only": label.upper() == "PRICE-ONLY",
        "labelling": dict(labelling),
        "filing_driven_variant": labelling.get("filing_driven_variant"),
        "windows": raw.get("windows") or {},
        "cost_convention": raw.get("cost_convention") or {},
        "clusters": clusters,
        "cluster_count": len(clusters),
        "disclosure": ("the run is the %s variant; the filing-driven variant is %s"
                       % (label, labelling.get("filing_driven_variant") or NOT_MEASURED)),
    }


def render_long_horizon(book: Dict[str, Any], summary: Optional[Dict[str, Any]] = None) -> str:
    """The printed long-horizon summary. MISSING years print as MISSING; an empty book prints as
    NOT MEASURED, never as 0.00."""
    summary = summary or long_horizon_summary(book)
    L: List[str] = []
    add = L.append
    W = 100
    add("=" * W)
    add("SYSTEM B -- LONG-HORIZON (30-YEAR) SUMMARY")
    add("record: %s" % book.get("record"))
    add("feed  : %s" % (book.get("feed") or LONG_HORIZON_FEED))
    add("=" * W)
    add("  %-20s %-8s %6s %6s %8s %14s %9s" %
        ("BOT", "SYMBOL", "YEARS", "POS", "RATIO", "NET$", "TRADES"))
    for r in summary["rows"]:
        add("  %-20s %-8s %6d %6d %8s %14s %9d" %
            (r["bot_id"], r["symbol"] or "-", r["measured_year_count"], r["positive_years"],
             r["positive_year_ratio"] or NOT_MEASURED, _fmt(r["net"]), r["trades"]))
    add("")
    add("  A MISSING year is ABSENCE OF DATA, never a loss. An empty book is NOT MEASURED, "
        "never 0.")
    for r in summary["rows"]:
        if r["missing_years"]:
            add("  %s (no data served, never a loss) %s: %s"
                % (MISSING, r["bot_id"], ", ".join(str(y) for y in r["missing_years"])))
        if not r["net_measured"]:
            add("  NOT MEASURED %s: %s" % (r["bot_id"], r["not_measured_reason"] or "empty book"))
    add("  the ratio denominator is the MEASURED year count, never the calendar span")
    add("  no bot in this book is certified here: this is the long-horizon measurement only")
    add("=" * W)
    return "\n".join(L)


def render_dcc_run(run: Dict[str, Any]) -> str:
    """The printed DCC long-horizon run. It carries the run's label; the label is not optional."""
    L: List[str] = []
    add = L.append
    W = 100
    add("=" * W)
    add("SYSTEM B -- DCC LONG-HORIZON RUN")
    add("run   : %s   repo: %s" % (run["run"], run.get("repo")))
    add("LABEL : %s   (price-only: %s)" % (run["label"], run["price_only"]))
    statement = (run.get("labelling") or {}).get("statement")
    if statement:
        add("  %s" % statement)
    add("  filing-driven variant: %s" % (run.get("filing_driven_variant") or NOT_MEASURED))
    add("-" * W)
    add("  %-30s %14s %14s" % ("CLUSTER", "IR @0bps", "IR @measured"))
    measured_mean = (run.get("cost_convention") or {}).get("measured_mean_bps")
    for name in sorted(run["clusters"]):
        ir = run["clusters"][name]["ir"]
        zero = (ir.get("cost_0.0_bps") or {}).get("information_ratio")
        measured = None
        if measured_mean is not None:
            measured = (ir.get("cost_%s_bps" % measured_mean) or {}).get("information_ratio")
        if measured is None:
            for key in sorted(ir):
                if key.startswith("cost_") and key != "cost_0.0_bps":
                    measured = ir[key].get("information_ratio")
                    break
        add("  %-30s %14s %14s" % (name, _fmt(zero, "%.4f"), _fmt(measured, "%.4f")))
    add("")
    add("  THIS RUN IS %s. Presenting it as filing-driven would be a fabrication." % run["label"])
    add("=" * W)
    return "\n".join(L)


# ================================================================ the evolution surface
#
# THE LOOP'S OWN STATE, CARRIED BY THE PRODUCT. The failure ledger, the refusals, the lineage and
# the eliminated regions existed in records no report read — so the product could not show its own
# evolution, which is the thing a governance product sells. This section wires them in: the failure
# ledger BY CAUSE CLASS, the refusals WITH THEIR REASONS, the lineage EDGES, the eliminated REGIONS
# and CELLS, and the current ``n_trials`` with the deflated-Sharpe bar it implies (so a reader can
# see the bar RISE as the family grows).
#
# It REPORTS what has been TRIED and ELIMINATED — not a result. It re-tunes nothing, evaluates no
# candidate, promotes nothing, and makes no performance claim: the 14 bots stay WITHHELD. ``None``
# = NOT MEASURED, never 0; an EMPTY lineage is reported as EMPTY, never omitted.
#
# The reader is ``tools/evolution_surface.py`` — one module, reused. Nothing here re-derives it.

#: The root the evolution surface reads by default (the repo this report lives in).
EVOLUTION_ROOT_DEFAULT = _ROOT


def evolution_section(root: Optional[str] = None) -> Dict[str, Any]:
    """Section 6 of the product: the loop's own evolution state, as a dict.

    Thin by design: the derivation lives in one module (``tools/evolution_surface.py``) and this is
    the report's own boundary around it, so there is exactly one source of truth for every number.
    """
    return build_evolution_state(root=root)


# ================================================================ the report


def _result_from(econ: Dict[str, Any]) -> Dict[str, Any]:
    return {"total_return": econ["total_return"], "gate_passed": gate(econ)["gate_passed"]}


def build_report(definition: Dict[str, Any]) -> Dict[str, Any]:
    """The whole verification report for one bot definition, as a dict.

    ORDER IS STRUCTURAL (the frozen contract enforces it): ``pre_register`` -> ``record_dev`` ->
    ``record_baseline_test`` -> ``record_test`` -> ``record_alternative_test``. The verdict is then
    DERIVED — never declared — by ``ReSpec.verdict()`` and the decisive ``strict_verdict()``.
    """
    bot_id = str(definition.get("bot_id") or "UNNAMED_BOT")
    dev = tuple(definition["dev"])          # type: ignore[arg-type]
    test = tuple(definition["test"])        # type: ignore[arg-type]
    if len(dev) != 2 or len(test) != 2:
        raise ValueError("'dev' and 'test' must each be a [start, end] ISO date pair")
    start_equity = float(definition.get("start_equity", 10_000.0))

    # --- the per-basket cost: REQUIRED. A programme-wide constant is the defect the cost model
    # exists to prevent, so there is no silent default here.
    if definition.get("cost_bps") is None:
        raise ValueError(
            "the definition declares no 'cost_bps'. The cost is charged PER BASKET, not as one "
            "programme-wide constant (measured means ranged 22.6 to 124 bps by universe — see "
            "docs/WAVE_FIX2_BRIEF.md §3). Set this bot's own measured mean, e.g. \"cost_bps\": 47.0")
    cost_bps = float(definition["cost_bps"])
    cost_basis = str(definition.get("cost_basis")
                     or "declared by the bot definition (per-basket measured mean)")
    round_trip = bool(definition.get("cost_round_trip", True))

    trades, source = load_book(definition)

    # --- 1. realised / carried split
    split = realised_carried_split(trades)

    # --- 2. attribution (DEV and TEST), via the frozen separation()
    attribution = {"dev": attribute(trades, dev), "test": attribute(trades, test)}

    # --- the windows' economics on the REALISED book, with this basket's own cost
    dev_econ = economics(trades, dev, cost_bps, start_equity, round_trip)
    test_econ = economics(trades, test, cost_bps, start_equity, round_trip)
    dev_gate = gate(dev_econ)
    test_gate = gate(test_econ)

    # --- 3. cost model (per basket)
    one_way = economics(trades, test, cost_bps, start_equity, round_trip=False)
    gross_only = economics(trades, test, 0.0, start_equity, round_trip)
    cost_model = {
        "charged_bps_per_position_change": cost_bps,
        "round_trip": round_trip,
        "charged_bps_round_trip": cost_bps * (2.0 if round_trip else 1.0),
        "basis": cost_basis,
        "per_basket": True,
        "programme_wide_constant_used": False,
        "test_cost_usd": test_econ["cost"],
        "test_cost_unpriceable_trades": test_econ["cost_unpriceable"],
        "sensitivity": {
            "round_trip_net_usd": test_econ["net"],
            "one_way_net_usd": one_way["net"],
            "gross_no_cost_usd": gross_only["net"],
        },
        "reference_range_bps": list(BASKET_COST_REFERENCE_BPS),
        "reference_source": BASKET_COST_REFERENCE_SOURCE,
        "note": ("the charged value is THIS basket's own measured mean, never the programme "
                 "constant; the reference range is where a stranger picks theirs from"),
    }

    # --- 4. out-of-sample result
    out_of_sample = dict(test_econ)
    out_of_sample["gate"] = test_gate
    out_of_sample["alternative_total_return"] = _num(definition.get("alternative_test_total_return"))

    # --- 5. the decisive gate: the frozen contract, driven by the bot's own numbers
    respec = ReSpec(bot_id=bot_id, dev=dev, test=test)
    respec.pre_register(
        rule=str(definition.get("rule") or "the bot as defined (no re-specification applied)"),
        params=dict(definition.get("params") or {}),
        attribution={"separation": attribution["dev"]["separation"],
                     "separating": attribution["dev"]["separating"],
                     "n": attribution["dev"]["n"], "n_win": attribution["dev"]["n_win"],
                     "n_loss": attribution["dev"]["n_loss"],
                     "window": "DEV %s..%s" % dev})
    respec.record_dev(total_return=dev_econ["total_return"],
                      gate_passed=dev_gate["gate_passed"])
    baseline = definition.get("baseline_test") or {}
    respec.record_baseline_test(total_return=_num(baseline.get("total_return")),
                                gate_passed=baseline.get("gate_passed"))
    respec.record_test(total_return=test_econ["total_return"],
                       gate_passed=test_gate["gate_passed"],
                       attribution={"separation": attribution["test"]["separation"],
                                    "separating": attribution["test"]["separating"],
                                    "n": attribution["test"]["n"], "n_win": attribution["test"]["n_win"],
                                    "n_loss": attribution["test"]["n_loss"],
                                    "window": "TEST %s..%s" % test})
    alternative_tr = _num(definition.get("alternative_test_total_return"))
    respec.record_alternative_test(total_return=alternative_tr, gate_passed=None)

    decisive = {
        "verdict": respec.verdict(),
        "strict_verdict": respec.strict_verdict(),
        "beats_alternative": respec.beats_alternative(),
        "alternative_gap_pp": respec.alternative_gap_pp(),
        "alternative_total_return": alternative_tr,
        "baseline_total_return": _num(baseline.get("total_return")),
        "rule": ("strict_verdict() is DECISIVE: a gate pass that does not beat buy-and-hold on the "
                 "same window and axis is 'loses-to-alternative', whatever its own P&L says; a pass "
                 "against an unmeasured alternative is refused, not granted"),
        "certified": respec.strict_verdict() == "fixed",
    }

    report: Dict[str, Any] = {
        "product": "System B — the verification report (one command, any bot, an honest report)",
        "bot_id": bot_id,
        "symbol": definition.get("symbol"),
        "source": source,
        "windows": {"dev": list(dev), "test": list(test)},
        "start_equity": start_equity,
        "contract_size": float(definition.get("contract_size", 1.0)),
        "required_sections": list(REQUIRED_SECTIONS),
        "realised_carried_split": split,
        "attribution": attribution,
        "cost_model": cost_model,
        "out_of_sample_result": out_of_sample,
        "decisive_gate": decisive,
        "dev_result": dict(dev_econ, gate=dev_gate),
        "verdict": respec.verdict(),
        "strict_verdict": respec.strict_verdict(),
        "disclosure": DISCLOSURE,
        "evidence_boundary": EVIDENCE_BOUNDARY,
    }
    return report


# ================================================================ rendering


def _fmt(value: Optional[float], spec: str = "%.2f") -> str:
    return NOT_MEASURED if value is None else (spec % value)


def _fmt_bool(value: Optional[bool]) -> str:
    return NOT_MEASURED if value is None else ("yes" if value else "no")


def render(report: Dict[str, Any]) -> str:
    """The printed report. Every one of the five required sections is present, in order."""
    L: List[str] = []
    add = L.append
    W = 100
    add("=" * W)
    add("SYSTEM B — VERIFICATION REPORT")
    add("bot: %s   symbol: %s   source: %s" % (report["bot_id"], report["symbol"], report["source"]))
    add("DEV %s..%s   TEST %s..%s   deposit %.2f"
        % (report["windows"]["dev"][0], report["windows"]["dev"][1],
           report["windows"]["test"][0], report["windows"]["test"][1], report["start_equity"]))
    add("=" * W)
    add("Evidence boundary: %s" % report["evidence_boundary"])

    # ---- 1. realised / carried
    add("")
    add("-" * W)
    add("1. REALISED / CARRIED SPLIT — MT5 force-closes at the window boundary ('%s')" % BOUNDARY_COMMENT)
    add("-" * W)
    s = report["realised_carried_split"]
    add("  %-6s %8s %9s %8s %8s %12s %12s %12s" %
        ("YEAR", "CLOSED", "REALISED", "CARRIED", "WINS(R)", "REPORTED$", "CARRIED$", "REALISED$"))
    for row in s["per_year"]:
        add("  %-6s %8d %9d %8d %8d %12.2f %12.2f %12.2f" %
            (row["year"] if row["year"] is not None else "?",
             row["closed"], row["realised"], row["carried"], row["realised_wins"],
             row["reported_net"], row["carried_net"], row["realised_net"]))
    t = s["totals"]
    add("  %-6s %8d %9d %8d %8d %12.2f %12.2f %12.2f" %
        ("SUM", t["closed"], t["realised"], t["carried"], t["realised_wins"],
         t["reported_net"], t["carried_net"], t["realised_net"]))
    add("  carried/reported ratio: %s" % _fmt(s["carried_to_reported_ratio"], "%.4fx"))
    fr = s["fleet_reference"]
    add("  FLEET REFERENCE (measured, cited): +%.2f carried on %.2f realised — %s"
        % (fr["carried_net_usd"], fr["realised_net_usd"], fr["source"]))
    add("  The reported net is carry + realised; a profit that is CARRY is not edge.")

    # ---- 2. attribution
    add("")
    add("-" * W)
    add("2. ATTRIBUTION — which features separate winners from losers (AUC; None = NOT MEASURED)")
    add("-" * W)
    for win in ("dev", "test"):
        a = report["attribution"][win]
        add("  %s %s..%s   n=%d  n_win=%d  n_loss=%d"
            % (win.upper(), a["window"][0], a["window"][1], a["n"], a["n_win"], a["n_loss"]))
        if not a["ranked"]:
            add("    NO FEATURES SUPPLIED — every feature is %s" % NOT_MEASURED)
        add("    %-18s %-14s %8s %8s   %s" % ("FEATURE", "AUC", "n_win", "n_loss", "SEPARATES?"))
        for name, auc, nw, nl in a["ranked"]:
            sep = auc is not None and abs(auc - 0.5) >= 0.10
            add("    %-18s %-14s %8d %8d   %s"
                % (name, _fmt(auc, "%.4f"), nw, nl, "YES" if sep else "-"))
        add("    separating: %s" % (", ".join(a["separating"]) or "NONE"))

    # ---- 3. cost model
    add("")
    add("-" * W)
    add("3. COST MODEL — charged PER BASKET, not one programme-wide constant")
    add("-" * W)
    c = report["cost_model"]
    add("  charged: %.3f bps per position change (%s) = %.3f bps round trip"
        % (c["charged_bps_per_position_change"],
           "round trip" if c["round_trip"] else "one-way",
           c["charged_bps_round_trip"]))
    add("  basis  : %s" % c["basis"])
    add("  per-basket: %s   programme-wide constant used: %s"
        % (c["per_basket"], c["programme_wide_constant_used"]))
    add("  TEST cost: %s USD   (trades whose cost could not be priced: %d)"
        % (_fmt(c["test_cost_usd"]), c["test_cost_unpriceable_trades"]))
    add("  sensitivity (TEST net): round trip %s | one-way %s | gross, no cost %s"
        % (_fmt(c["sensitivity"]["round_trip_net_usd"]),
           _fmt(c["sensitivity"]["one_way_net_usd"]),
           _fmt(c["sensitivity"]["gross_no_cost_usd"])))
    add("  reference range across universes: %s bps (%s) — pick YOUR basket's mean"
        % (", ".join("%.1f" % b for b in c["reference_range_bps"]), c["reference_source"]))

    # ---- 4. out-of-sample
    add("")
    add("-" * W)
    add("4. OUT-OF-SAMPLE RESULT (TEST %s..%s)" % tuple(report["windows"]["test"]))
    add("-" * W)
    o = report["out_of_sample_result"]
    add("  trades=%d  gross=%s  cost=%s  NET=%s  total_return=%s"
        % (o["trades"], _fmt(o["gross"]), _fmt(o["cost"]), _fmt(o["net"]),
           _fmt(o["total_return"], "%.6f")))
    add("  years %d/%d positive (need %d)  concentration=%s  hit_rate=%s"
        % (o["positive_years"], len(o["years"]), o["years_required"],
           _fmt(o["concentration"], "%.4f"), _fmt(o["hit_rate"], "%.4f")))
    g = o["gate"]
    add("  gate: net>0 %s | years %s | concentration %s -> %s"
        % (_fmt_bool(g["net_ok"]), _fmt_bool(g["years_ok"]), _fmt_bool(g["concentration_ok"]),
           "PASS" if g["gate_passed"] else ("FAIL" if g["gate_passed"] is False else NOT_MEASURED)))
    add("  per-year net: %r" % ({y: round(v["net"], 2) for y, v in sorted(o["per_year"].items())}))

    # ---- 5. decisive gate
    add("")
    add("-" * W)
    add("5. DECISIVE GATE — strict_verdict() (beat the alternative, or it is not a pass)")
    add("-" * W)
    d = report["decisive_gate"]
    add("  TEST total_return ........ %s" % _fmt(report["out_of_sample_result"]["total_return"], "%.6f"))
    add("  baseline (unmodified) .... %s" % _fmt(d["baseline_total_return"], "%.6f"))
    add("  ALTERNATIVE (buy-and-hold) %s   on the SAME window and axis"
        % _fmt(d["alternative_total_return"], "%.6f"))
    add("  gap vs alternative ....... %s pp" % _fmt(d["alternative_gap_pp"]))
    add("  beats the alternative .... %s" % _fmt_bool(d["beats_alternative"]))
    add("")
    add("  verdict()          : %s   (profitability gate, back-compatible)" % d["verdict"])
    add("  strict_verdict()   : %s   <-- DECISIVE" % d["strict_verdict"])
    if not d["certified"]:
        add("  NOT CERTIFIED: the decisive gate did not return 'fixed'. This report tells the truth")
        add("  about a bot that does not beat the alternative it could have been spent on instead.")

    add("")
    add("-" * W)
    add("DISCLOSURE: %s" % report["disclosure"])
    add("=" * W)
    return "\n".join(L)


# ================================================================ CLI


def _example_definition() -> Dict[str, Any]:
    """A runnable example: a synthetic bot that CLEARS the profitability gate on TEST and still
    LOSES to buy-and-hold — so the decisive gate shows its teeth (``loses-to-alternative``). Every
    number is the definition's own; the tool invents nothing.

    Shape: per year, two realised wins and one realised loss, plus a CARRIED (boundary) winner in
    TEST that must NOT count as profit. With lots 0.05 the round-trip cost is 51.70 USD per trade
    at this basket's 47 bps, so the gate is decided after cost, not before it.
    """
    def deal(year, side, entry, exit_, stop, take, profit, comment, features):
        return {"year": year, "side": side, "lots": 0.05,
                "entry_time": "%d.01.15 10:00:00" % year, "entry_price": entry,
                "exit_time": "%d.01.15 14:00:00" % year, "exit_price": exit_,
                "stop_price": stop, "take_price": take,
                "profit": profit, "commission": 0.0, "swap": 0.0, "comment": comment,
                "features": features}
    trades: List[Dict[str, Any]] = []
    for year in (2019, 2020, 2021, 2022):                 # DEV: two wins, one loss
        trades.append(deal(year, "buy", 1.1000, 1.1010, 1.0950, 1.1010, 200.0, "tp 1.10100",
                           {"zscore": 1.4, "atr_pct": 0.0010, "offset_atr": 0.20}))
        trades.append(deal(year, "sell", 1.1000, 1.0990, 1.1030, 1.0980, 150.0, "tp 1.09800",
                           {"zscore": -1.2, "atr_pct": 0.0009, "offset_atr": 0.12}))
        trades.append(deal(year, "buy", 1.1000, 1.0994, 1.0950, 1.1050, -60.0, "sl 1.09500",
                           {"zscore": 0.2, "atr_pct": 0.0008, "offset_atr": -0.10}))
    for year in (2023, 2024):                             # TEST: two wins, one loss, one carried
        trades.append(deal(year, "buy", 1.1000, 1.1010, 1.0950, 1.1010, 200.0, "tp 1.10100",
                           {"zscore": 1.3, "atr_pct": 0.0011, "offset_atr": 0.18}))
        trades.append(deal(year, "sell", 1.1000, 1.0990, 1.1030, 1.0980, 150.0, "tp 1.09800",
                           {"zscore": -1.1, "atr_pct": 0.0010, "offset_atr": 0.11}))
        trades.append(deal(year, "buy", 1.1000, 1.0994, 1.0950, 1.1050, -60.0, "sl 1.09500",
                           {"zscore": 0.3, "atr_pct": 0.0009, "offset_atr": -0.08}))
        trades.append({"year": year, "side": "buy", "lots": 0.05,
                       "entry_time": "%d.12.30 10:00:00" % year, "entry_price": 1.1000,
                       "exit_time": "%d.12.31 23:00:00" % year, "exit_price": 1.1200,
                       "stop_price": 1.0950, "take_price": 1.1500,
                       "profit": 200.0, "commission": 0.0, "swap": 0.0,
                       "comment": BOUNDARY_COMMENT,
                       "features": {"zscore": 0.9, "atr_pct": 0.0010, "offset_atr": 0.05}})
    return {
        "bot_id": "Example_SyntheticLoser",
        "symbol": "EURUSD",
        "dev": ["2019-01-01", "2022-12-31"],
        "test": ["2023-01-01", "2024-12-31"],
        "start_equity": 10000.0,
        "contract_size": 100000.0,
        "cost_bps": 47.0,
        "cost_basis": "this basket's own measured mean (example value; see WAVE_FIX2_BRIEF §3)",
        "cost_round_trip": True,
        "rule": "the example bot as defined (no re-specification applied)",
        "trades": trades,
        "baseline_test": {"total_return": 0.010, "gate_passed": False},
        "alternative_test_total_return": 0.30,
    }


def _fleet_summary() -> str:
    """The fleet's realised/carried split, reproduced live by the hardened split tool."""
    pattern = os.path.join(_ROOT, "docs", "multi_year*", "*.htm")
    paths = sorted(glob.glob(pattern))
    if not paths:
        return "no archived reports matched %s" % pattern
    splits = [realised_split(parse_report(p)) for p in paths]
    carried = sum(s.carried_net or 0.0 for s in splits)
    realised = sum(s.realised_net or 0.0 for s in splits)
    reported = sum(s.reported_net or 0.0 for s in splits)
    flagged = sum(1 for s in splits if s.flagged)
    return ("fleet: %d reports | carried %.2f | realised %.2f | reported %.2f | flagged %d"
            % (len(splits), carried, realised, reported, flagged))


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="verification_report",
        description="System B — the verification report as a product: one command, any bot, an "
                    "honest report (realised/carried split, attribution, per-basket cost, "
                    "out-of-sample result, and the decisive strict_verdict()).")
    parser.add_argument("definition", nargs="?", default=None,
                        help="the bot definition JSON (see --example)")
    parser.add_argument("--json", action="store_true", help="emit the structured report as JSON")
    parser.add_argument("--out", default=None, help="write the JSON report to this path")
    parser.add_argument("--example", action="store_true", help="print a runnable example definition")
    parser.add_argument("--fleet", action="store_true",
                        help="print the fleet's realised/carried split (the hardened split tool)")
    parser.add_argument("--long-horizon", default=None, metavar="Y1.json",
                        help="print the 30-year long-horizon summary from the per-bot record")
    parser.add_argument("--reconcile", action="store_true",
                        help="with --long-horizon: cross-check the archived .htm corpus against "
                             "the record (a year with no report is MISSING, never a zero)")
    parser.add_argument("--dcc", default=None, metavar="Y2.json",
                        help="print the DCC long-horizon run WITH its label (price-only)")
    parser.add_argument("--evolution", nargs="?", const=EVOLUTION_ROOT_DEFAULT, default=None,
                        metavar="ROOT",
                        help="print the loop's own evolution state (the failure ledger by cause "
                             "class, the refusals with their reasons, the lineage edges, the "
                             "eliminated regions and cells, and the deflated-Sharpe bar at the "
                             "current n_trials); ROOT defaults to this repo")
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.example:
        print(json.dumps(_example_definition(), indent=2))
        return 0
    if args.fleet:
        print(_fleet_summary())
        return 0
    if args.long_horizon:
        try:
            book = load_long_horizon(args.long_horizon)
        except (OSError, ValueError) as exc:
            sys.stderr.write("error: cannot read the long-horizon record: %s\n" % exc)
            return 2
        summary = long_horizon_summary(book)
        if not book.get("bots"):
            sys.stderr.write("error: the long-horizon record carries no bots\n")
            return 2
        if args.reconcile:
            print(render_long_horizon(book, summary))
            print(json.dumps(reconcile_long_horizon(book), indent=2, sort_keys=True, default=str))
        elif args.json:
            print(json.dumps({"book": book, "summary": summary}, indent=2, sort_keys=True,
                             default=str))
        else:
            print(render_long_horizon(book, summary))
        return 0
    if args.dcc:
        try:
            run = dcc_long_horizon(args.dcc)
        except (OSError, ValueError) as exc:
            sys.stderr.write("error: cannot read the DCC record: %s\n" % exc)
            return 2
        if args.json:
            print(json.dumps(run, indent=2, sort_keys=True, default=str))
        else:
            print(render_dcc_run(run))
        return 0
    if args.evolution:
        state = evolution_section(args.evolution)
        if not state["sources"]["present_count"]:
            sys.stderr.write(
                "error: the evolution surface found no loop artifacts under %s (expected "
                "%s); the state is NOT MEASURED rather than reported as zero\n"
                % (args.evolution, ", ".join(sorted(state["sources"]["missing"]))))
            return 2
        if args.json:
            print(json.dumps(state, indent=2, sort_keys=True, default=str))
        else:
            print(render_evolution(state))
        return 0
    if not args.definition:
        parser.print_help()
        return 2

    try:
        with open(args.definition, "r", encoding="utf-8") as fh:
            definition = json.load(fh)
    except (OSError, ValueError) as exc:
        sys.stderr.write("error: cannot read the bot definition: %s\n" % exc)
        return 2
    if not isinstance(definition, dict):
        sys.stderr.write("error: the bot definition must be a JSON object\n")
        return 2

    try:
        report = build_report(definition)
    except (KeyError, ValueError) as exc:
        sys.stderr.write("error: bad bot definition: %s\n" % exc)
        return 2

    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, sort_keys=True, default=str)

    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True, default=str))
    else:
        print(render(report))

    return 0 if report["decisive_gate"]["certified"] else 3


if __name__ == "__main__":
    raise SystemExit(main())
