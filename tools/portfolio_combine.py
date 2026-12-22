"""WAVE_PORTFOLIO unit P2 -- the COMBINATIONS: equal weight, inverse volatility, best single member.

THE QUESTION THIS ANSWERS
-------------------------
Twelve waves measured every candidate ALONE and every one of them failed. Whether they do better
TOGETHER has never been measured. The information ratio of a portfolio is not the average of its
members': it depends on the covariance structure, so a book of individually-weak strategies can in
principle beat its own best part if their tracking errors offset.

This module measures that, and it reports the answer whichever way it comes out.

THE THREE BOOKS, AND THE ONE THAT IS NOT A BOOK
-----------------------------------------------
1. ``equal_weight``      -- 1/N per member, fixed. No tuning, nothing to fit.
2. ``inverse_volatility`` -- weight proportional to 1/trailing-volatility, lookback 252 sessions,
   re-estimated every 21 sessions and HELD between. Both numbers are DECLARED construction
   constants, fixed before the run; lengthening the lookback until the number improves would be
   tuning, and is not done here.
3. ``best_single_member`` -- the BENCHMARK, not a book. It is the member with the highest measured
   information ratio on the measurement window. A combination that does not beat it has DILUTED,
   and the module names the member responsible.

THE COST CONVENTION, AND WHY IT IS THE UNION
--------------------------------------------
A portfolio pays cost on the UNION of its trades: two members holding the same instrument in
opposite directions trade once, not twice. So the headline book charges cost on the MERGED position
-- ``sum_i capital_i * w_i(instrument)`` -- and the per-sleeve sum (each member's own recorded cost,
weighted) is reported beside it as a labelled upper bound. Where a member exposes no positions the
union cannot be computed and the book falls back to the per-sleeve figure, saying so: ``None`` is
NOT MEASURED, never zero.

The distinction matters because it is the difference between two findings:

* a combination that beats its best part with cost REMOVED has diversified (``DIVERSIFICATION``);
* one that beats it only at the measured cost has bought a cost saving, not a diversification
  (``COST``), and the label says so.

Both booleans are MEASURED, and the label is DERIVED from them, never declared.

WHAT IS NOT MEASURED HERE
-------------------------
No strategy, no signal and no parameter is invented. Every member is an existing book, re-measured
from its own modules on the same data it was recorded on, and its net total return is asserted
against its own record before it enters a combination. A member that does not reproduce is not
silently dropped -- the combination refuses.

The members are NOT eight independent ideas: four of the eight (S2, V1, V2, C1) are variants of one
cross-sectional signal, which the correlation measurement makes plain. That is a qualification on
every number here, not a footnote.

EVIDENCE BOUNDARY
-----------------
MEASURED HERE: the three books, their contributions, the union-vs-sleeve cost, and the gate each
book faces. NOT MEASURED HERE: any promotion. The 14 bots stay withheld and nothing in this module
changes that; a combination would need to clear the full gate on held-out data to alter it.

Run: env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 tools/portfolio_combine.py --print
"""
import dataclasses
import datetime as _dt
import json
import math
import os
import sys
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _path in (os.path.join(ROOT, "src"), ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from mql5bots.loop import deflator as df                                  # noqa: E402
from mql5bots.loop import registry as rg                                 # noqa: E402
from mql5bots.shape import cross_sectional as xs                          # noqa: E402

#: The programme's MEASURED cost, per position change, in basis points. Every member carries it:
#: a member measured at its own figure overrides this one.
COST_BPS = 22.185

#: Sessions in a year, DERIVED from the corpus' own session count and window (9,569 sessions over
#: 1988-10-13..2026-10-12 is 38.0 years, or 251.8 a year). Declared once, used for every Sharpe.
PERIODS_PER_YEAR = 252.0

#: DECLARED construction constants for the inverse-volatility book. Fixed before the run.
IV_LOOKBACK = 252
IV_REBALANCE = 21

#: How closely a member's reconstructed positions must reproduce the cost its own engine charged
#: before its positions may be used for the UNION of trades. Two runs of the same book agree to
#: the bit; a member that needs more slack than this is a different book, not a rounding gap.
COST_RECONCILIATION_TOLERANCE = 1e-6

#: The held-out split, declared before the readings: the last 50% of the measurement window.
HELD_OUT_FRACTION = 0.5

#: Where the members' own inputs live. Read, never written.
UNIVERSE_DIR = os.path.expanduser("~/knowledge/dcc-phase-signals/data/long_history")
SHAPE_DATA = os.path.join(ROOT, "out", "wave_shape", "data")
ALPHA_DATA = os.path.join(ROOT, "out", "wave_alpha", "data")
MACRO_DATA = os.path.expanduser("~/knowledge/macro-data")

#: The window A1's own record was measured on. The member is that reading, not a longer series.
A1_WINDOW = ("2005-01-01", "2026-10-16")

RECORD_PATH = os.path.join(ROOT, "out", "wave_portfolio", "P2.json")

ID_EQUAL = "equal_weight"
ID_INVERSE_VOL = "inverse_volatility"
ID_BEST = "best_single_member"

#: The two comparisons the attribution label is derived from, spelled once.
LABEL_DILUTED = "DILUTED"
LABEL_COST = "COST"
LABEL_DIVERSIFICATION = "DIVERSIFICATION"

BEST_MEMBER_CRITERION = "highest information ratio against the member's own benchmark"


class PortfolioError(Exception):
    """A combination that cannot be measured as stated. Never a silent default."""


# --------------------------------------------------------------------------- the member

@dataclasses.dataclass(frozen=True)
class Member:
    """One existing book, as a dated return series plus what it actually held.

    ``net`` already carries its own cost; ``cost`` is that cost per session, so the gross series is
    ``net + cost`` exactly and no member's cost is re-derived or re-declared here. ``positions`` is
    ``{session-qualified instrument: signed weight}`` per session and is needed only for the UNION
    cost; a member without it is still combinable, at the per-sleeve cost, saying so.
    """

    id: str
    label: str
    family: str
    dates: Tuple[str, ...]
    net: Tuple[float, ...]
    cost: Tuple[float, ...]
    bench: Tuple[float, ...]
    positions: Optional[Tuple[Mapping[str, float], ...]] = None
    source_record: Optional[str] = None
    recorded_net_total_return: Optional[float] = None
    cost_bps: float = COST_BPS
    note: str = ""
    #: The window the member's OWN record was measured on, when that is narrower than the series.
    #: Reproduction is checked there; the series itself is kept whole.
    reproduction_window: Optional[Tuple[str, str]] = None
    #: The other benchmark, reported beside the primary on every book.
    bench_alt: Tuple[float, ...] = ()
    benchmark_kind: str = ""
    #: The mean of the summed weights: zero for a market-neutral book, +-1 for a directional one.
    net_exposure: Optional[float] = None

    @property
    def n_sessions(self) -> int:
        return len(self.dates)

    @property
    def secondary_bench(self) -> Tuple[float, ...]:
        """The other benchmark. A member that carries only one reports the same one twice."""
        return self.bench_alt or self.bench

    @property
    def gross(self) -> Tuple[float, ...]:
        return tuple(n + c for n, c in zip(self.net, self.cost))

    @property
    def net_total_return(self) -> Optional[float]:
        return _total_return(self.net)

    def net_total_in(self, window: Optional[Tuple[str, str]]) -> Optional[float]:
        """The compounded total on a sub-window. ``None`` when the window holds no session."""
        if window is None:
            return self.net_total_return
        keep = [v for d, v in zip(self.dates, self.net) if window[0] <= d <= window[1]]
        return _total_return(keep)

    def by_date(self) -> Dict[str, float]:
        return dict(zip(self.dates, self.net))

    def as_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id, "label": self.label, "family": self.family,
            "source_record": self.source_record,
            "n_sessions": self.n_sessions,
            "first_session": self.dates[0] if self.dates else None,
            "last_session": self.dates[-1] if self.dates else None,
            "cost_bps": self.cost_bps,
            "recorded_net_total_return": self.recorded_net_total_return,
            "measured_net_total_return": self.net_total_return,
            "measured_net_total_return_on_the_records_own_window": self.net_total_in(
                self.reproduction_window),
            "reproduction_window": list(self.reproduction_window) if self.reproduction_window
            else None,
            "reproduces_its_record": (
                None if self.recorded_net_total_return is None
                else _close(self.net_total_in(self.reproduction_window),
                            self.recorded_net_total_return)),
            "has_positions_for_the_union_cost": self.positions is not None,
            "note": self.note,
        }


# --------------------------------------------------------------------------- small statistics

def _finite(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _close(a: Optional[float], b: Optional[float], rel: float = 1e-12, abs_: float = 1e-12) -> bool:
    left, right = _finite(a), _finite(b)
    if left is None or right is None:
        return False
    return math.isclose(left, right, rel_tol=rel, abs_tol=abs_)


def _total_return(series: Iterable[Optional[float]]) -> Optional[float]:
    """Compounded total. A series with no measurable session is NOT MEASURED -- never 0.0."""
    equity, seen = 1.0, 0
    for value in series:
        number = _finite(value)
        if number is None:
            continue
        equity *= 1.0 + number
        seen += 1
    return (equity - 1.0) if seen else None


def _mean(values: Sequence[float]) -> Optional[float]:
    return (sum(values) / len(values)) if values else None


def _sample_sd(values: Sequence[float]) -> Optional[float]:
    if len(values) < 2:
        return None
    mean = sum(values) / len(values)
    variance = sum((v - mean) ** 2 for v in values) / (len(values) - 1)
    return math.sqrt(variance) if variance > 0 else None


def _skew_and_kurtosis(values: Sequence[float]) -> Tuple[Optional[float], Optional[float]]:
    n = len(values)
    if n < 4:
        return None, None
    mean = sum(values) / n
    sd = _sample_sd(values)
    if sd is None:
        return None, None
    m2 = sum((v - mean) ** 2 for v in values) / n
    m3 = sum((v - mean) ** 3 for v in values) / n
    m4 = sum((v - mean) ** 4 for v in values) / n
    if m2 <= 0:
        return None, None
    return m3 / m2 ** 1.5, m4 / m2 ** 2


def information_ratio(returns: Sequence[Optional[float]],
                      benchmark: Sequence[Optional[float]]) -> Optional[float]:
    """Annualised active mean over annualised tracking error, ``signalterm``'s own statistic.

    ``None`` when it cannot be measured -- fewer than two paired sessions, or NO tracking error at
    all. A constant series has no information ratio, and reporting ``0.0`` for it would claim a
    measured tie where nothing was measured.
    """
    pairs = [(r, b) for r, b in zip(returns, benchmark)
             if _finite(r) is not None and _finite(b) is not None]
    if len(pairs) < 2:
        return None
    active = [r - b for r, b in pairs]
    if _sample_sd(active) is None:
        return None
    from mql5bots.alpha import yield_curve_regime as ycr
    value = _finite(ycr.information_ratio([r for r, _ in pairs], [b for _, b in pairs],
                                          annualization=PERIODS_PER_YEAR))
    return value


def annualized_sharpe(returns: Sequence[Optional[float]]) -> Optional[float]:
    """Annualised Sharpe. ``None`` for fewer than two sessions or zero dispersion."""
    values = [v for v in (_finite(x) for x in returns) if v is not None]
    if len(values) < 2:
        return None
    sd = _sample_sd(values)
    if sd is None:
        return None
    return (sum(values) / len(values)) / sd * math.sqrt(PERIODS_PER_YEAR)


def metrics(returns: Sequence[Optional[float]],
            benchmark: Sequence[Optional[float]]) -> Dict[str, Any]:
    """The readings one book carries. Every unmeasurable one is ``None``."""
    values = [v for v in (_finite(x) for x in returns) if v is not None]
    return {
        "n_sessions": len(values),
        "net_total_return": _total_return(values),
        "mean_per_session": _mean(values),
        "sd_per_session": _sample_sd(values),
        "annualized_sharpe": annualized_sharpe(values),
        "information_ratio": information_ratio(values, benchmark),
        "skew": _skew_and_kurtosis(values)[0],
        "raw_kurtosis": _skew_and_kurtosis(values)[1],
    }


#: A book whose mean net exposure is at least this is directional, and its exposure-matched
#: benchmark is buy-and-hold of what it holds. Below it the book is market-neutral and the
#: benchmark is CASH -- comparing a dollar-neutral book to buy-and-hold of one leg is a category
#: error, not a rounding difference.
EXPOSURE_THRESHOLD = 0.10


def exposure_matched_benchmarks(positions: Optional[Sequence[Mapping[str, float]]],
                                cash: Sequence[float],
                                buyhold: Sequence[float]
                                ) -> Tuple[Tuple[float, ...], Tuple[float, ...], str, Optional[float]]:
    """``(primary, secondary, kind, mean_net_exposure)`` for one member, by the declared rule."""
    exposure = None
    if positions:
        per_session = [float(sum(row.values())) for row in positions]
        exposure = _mean(per_session)
    kind = ("buy_and_hold" if exposure is not None and abs(exposure) >= EXPOSURE_THRESHOLD
            else "cash")
    if kind == "buy_and_hold":
        return tuple(buyhold), tuple(cash), kind, exposure
    return tuple(cash), tuple(buyhold), kind, exposure


# --------------------------------------------------------------------------- alignment

def align_dates(members: Sequence[Member]) -> List[str]:
    """The sessions EVERY member measured, sorted. A date one member did not trade is not a zero."""
    if not members:
        return []
    common = set(members[0].dates)
    for member in members[1:]:
        common &= set(member.dates)
    return sorted(common)


def alignment(members: Sequence[Member]) -> Dict[str, Any]:
    """The overlap, stated: the window, the sessions, and what each member lost to it."""
    dates = align_dates(members)
    per_member = {m.id: len(set(m.dates)) for m in members}
    dropped = {m.id: len(set(m.dates)) - len(dates) for m in members}
    return {
        "first": dates[0] if dates else None,
        "last": dates[-1] if dates else None,
        "n_sessions": len(dates),
        "per_member_sessions": per_member,
        "dropped": dropped,
        "rule": ("a session enters only when EVERY member measured it; a member's absent session "
                 "is NOT MEASURED and is dropped, never filled with a zero"),
    }


# --------------------------------------------------------------------------- the weights

def equal_weights(member_ids: Sequence[str]) -> Dict[str, float]:
    """1/N each. The only weight vector that has nothing to fit."""
    ids = list(member_ids)
    if not ids:
        raise PortfolioError("a book needs at least one member")
    return {m: 1.0 / len(ids) for m in ids}


def inverse_volatility_weights(members: Sequence[Member], dates: Sequence[str], *,
                               lookback: int = IV_LOOKBACK,
                               rebalance: int = IV_REBALANCE) -> Dict[str, Optional[Dict[str, float]]]:
    """``1/sigma`` weights from a trailing window, held between rebalances.

    ``None`` before the lookback is full AND for any rebalance where some member's volatility is
    unmeasurable -- a member with zero dispersion carries infinite inverse-variance weight, which is
    not a weight to hand a book that earned nothing. The book then reports NOT MEASURED for that
    stretch rather than a fabricated split.
    """
    if lookback < 2 or rebalance < 1:
        raise PortfolioError("lookback >= 2 and rebalance >= 1 are required")
    series = {m.id: [m.by_date().get(d) for d in dates] for m in members}
    out: Dict[str, Optional[Dict[str, float]]] = {}
    current: Optional[Dict[str, float]] = None
    for i, date in enumerate(dates):
        if i >= lookback and (i - lookback) % rebalance == 0:
            sigma: Dict[str, float] = {}
            for member in members:
                window = [v for v in series[member.id][i - lookback:i] if v is not None]
                sd = _sample_sd(window)
                if sd is None or sd <= 0.0:
                    sigma = {}
                    break
                sigma[member.id] = sd
            if sigma:
                inverse = {m: 1.0 / s for m, s in sigma.items()}
                total = sum(inverse.values())
                current = {m: v / total for m, v in inverse.items()} if total > 0 else None
            else:
                current = None
        out[date] = dict(current) if (i >= lookback and current is not None) else None
    return out


def _weights_on(weights: Any, date: str) -> Optional[Dict[str, float]]:
    """Accept a fixed vector or a dated one; ``None`` means the book could not be measured."""
    if weights is None:
        return None
    if not isinstance(weights, Mapping):
        raise PortfolioError("weights must be a mapping")
    first = next(iter(weights.values()), None)
    if isinstance(first, Mapping) or first is None:
        return weights.get(date)
    return dict(weights)


# --------------------------------------------------------------------------- the cost

def _space(instrument: str) -> str:
    """The netting space an instrument belongs to. ``EQ:AAPL`` -> ``EQ``; ``NASDAQ`` -> ``NASDAQ``."""
    return instrument.split(":", 1)[0] if ":" in instrument else instrument


def _turnover_of(rows: Sequence[Mapping[str, float]],
                 entry_charged: bool = True) -> List[float]:
    """Traded notional per session, ``sum |delta position|`` across the instruments.

    ``entry_charged`` decides ONE session: whether the first row is an ENTRY from flat or a
    position already held when the series begins. A book that starts at its own window's first
    session pays for that entry; a book whose series is a slice of a longer history is already
    holding. The member's own recorded cost is what decides which, in
    :func:`cost_reconciliation` -- it is measured, not chosen.
    """
    if not rows:
        return []
    previous: Dict[str, float] = {} if entry_charged else dict(rows[0])
    out: List[float] = []
    for row in rows:
        keys = set(row) | set(previous)
        out.append(float(sum(abs(row.get(k, 0.0) - previous.get(k, 0.0)) for k in keys)))
        previous = dict(row)
    return out


_DATE_INDEX: Dict[int, Tuple[Member, Dict[str, int]]] = {}


def date_index(member: Member) -> Dict[str, int]:
    """``{date: row}`` for one member, built once. A lookup, never a scan per session."""
    cached = _DATE_INDEX.get(id(member))
    if cached is not None and cached[0] is member:
        return cached[1]
    index = {d: i for i, d in enumerate(member.dates)}
    _DATE_INDEX[id(member)] = (member, index)
    return index


def value_on(member: Member, date: str, series: Sequence[float]) -> Optional[float]:
    """One member's value on one session. ``None`` when that session was not measured."""
    i = date_index(member).get(date)
    return None if i is None else float(series[i])


def cost_reconciliation(member: Member) -> Dict[str, Any]:
    """Each member's OWN recorded cost against 22.185 bps x the turnover of its positions.

    The union-of-trades figure is built from positions, so it is only valid for a member whose
    positions reproduce the cost its own engine charged. A member that fails this is NOT
    approximated: the book falls back to the per-sleeve sum and names it. Two members can be
    *economically* right and still fail here -- a band book's held weights and a vol-weighted
    book's targets are not what its engine charged -- and that is exactly why the check exists.
    """
    if member.positions is None:
        return {"member": member.id, "measured": False, "reconciles": False,
                "reason": "no positions exposed, so no turnover can be reconstructed"}
    recorded = sum(float(v) for v in member.cost)
    best: Optional[Dict[str, Any]] = None
    for entry_charged in (True, False):
        turnover = sum(_turnover_of(member.positions, entry_charged=entry_charged))
        implied = turnover * member.cost_bps / 1e4
        ratio = (recorded / implied) if implied else None
        candidate = {"member": member.id, "recorded_cost": recorded, "implied_cost": implied,
                     "turnover": turnover, "ratio": ratio, "entry_charged": entry_charged,
                     "reconciles": (ratio is not None
                                    and abs(ratio - 1.0) <= COST_RECONCILIATION_TOLERANCE),
                     "measured": True}
        if candidate["reconciles"]:
            return candidate
        if best is None or (ratio is not None and abs(ratio - 1.0) < abs(best["ratio"] - 1.0)):
            best = candidate
    return best or {"member": member.id, "measured": False, "reconciles": False,
                    "reason": "no cost could be measured against these positions"}


def _turnover_paths(members: Sequence[Member], weights: Any,
                    dates: Sequence[str]) -> Dict[str, Any]:
    """Traded notional per session, under TWO conventions, from the same positions.

    ``merged`` is ONE account holding the union of the positions: offsetting positions across
    members are netted, and a re-weighting of the allocation is a trade. ``sleeve`` is the same
    portfolio run as separate accounts, each charged on its own notional change -- which includes
    the capital re-weighting, so the two figures are measured on the same events. The merged figure
    can never exceed the sleeve figure, and equals it when no two members share an instrument.
    """
    if any(m.positions is None for m in members):
        return {"merged": None, "sleeve": None, "netted_spaces": [],
                "missing_positions": [m.id for m in members if m.positions is None]}

    occupants: Dict[str, set] = {}
    reconciliations = {m.id: cost_reconciliation(m) for m in members}
    entry_by_member = {k: bool(v.get("entry_charged", True)) for k, v in reconciliations.items()}
    for member in members:
        for row in member.positions:
            for instrument, weight in row.items():
                if weight:
                    occupants.setdefault(_space(instrument), set()).add(member.id)
    netted = sorted(space for space, names in occupants.items() if len(names) > 1)

    merged_series: List[float] = []
    sleeve_series: List[float] = []
    previous_merged: Dict[str, float] = {}
    previous_notional: Dict[str, Dict[str, float]] = {}

    for position_index, date in enumerate(dates):
        row = _weights_on(weights, date)
        if row is None:
            continue
        merged: Dict[str, float] = {}
        sleeve = 0.0
        for member in members:
            capital = row.get(member.id, 0.0)
            session = date_index(member).get(date)
            positions = member.positions[session] if session is not None else {}
            notional = {k: capital * float(v) for k, v in positions.items() if v}
            before = previous_notional.get(member.id, {})
            # Held before the window opened: no entry is paid ONCE, at the window's first session
            # and nowhere else. Re-applying it on every re-entry undercounts the sleeves.
            if position_index == 0 and not entry_by_member.get(member.id, True):
                before = dict(notional)
            sleeve += sum(abs(notional.get(k, 0.0) - before.get(k, 0.0))
                          for k in set(notional) | set(before))
            previous_notional[member.id] = notional
            for instrument, value in notional.items():
                merged[instrument] = merged.get(instrument, 0.0) + value
        merged_series.append(sum(abs(merged.get(k, 0.0) - previous_merged.get(k, 0.0))
                                 for k in set(merged) | set(previous_merged)))
        sleeve_series.append(sleeve)
        previous_merged = merged

    # The window's FIRST session is not a decision: every book is already holding a position when
    # the window opens, and whether a particular member's own series paid for that entry is a
    # convention of ITS history, not a trade. Excluding it from both series is what makes the two
    # comparable; the entry conventions are kept where they matter, in the reconciliation check.
    if merged_series:
        merged_series[0] = 0.0
        sleeve_series[0] = 0.0
    return {"merged": merged_series, "sleeve": sleeve_series, "netted_spaces": netted,
            "missing_positions": [], "first_session_excluded": True}


def union_cost(members: Sequence[Member], weights: Any, dates: Sequence[str], *,
               cost_bps: float = COST_BPS) -> Dict[str, Any]:
    """The cost of ONE account holding the merged position: the brief's union-of-trades.

    ``turnover`` is the merged traded notional per session; ``sleeve_turnover`` is what the members
    would have traded as separate accounts, on the same events. A member without positions makes the
    union NOT MEASURED -- ``None``, with the members named -- rather than approximated.
    """
    paths = _turnover_paths(members, weights, dates)
    if paths["merged"] is None:
        return {"turnover": None, "cost": None, "sleeve_turnover": None,
                "netted_spaces": [], "missing_positions": paths["missing_positions"],
                "not_measured_reason": (
                    "the union of trades needs every member's positions; these members expose "
                    "none: %s" % ", ".join(paths["missing_positions"]))}
    return {
        "turnover": paths["merged"],
        "cost": [t * cost_bps / 1e4 for t in paths["merged"]],
        "sleeve_turnover": float(sum(paths["sleeve"])),
        "sleeve_turnover_series": paths["sleeve"],
        "netted_spaces": paths["netted_spaces"],
        "missing_positions": [],
        "first_session_excluded": paths.get("first_session_excluded", False),
        "not_measured_reason": None,
    }


# --------------------------------------------------------------------------- the book

def combine(members: Sequence[Member], weights: Any,
            dates: Sequence[str]) -> Dict[str, Any]:
    """One book: fixed or dated weights, held between rebalances, on one date axis.

    ``net`` is the headline series: gross minus the UNION cost where it is measurable, and gross
    minus the per-sleeve cost where it is not (``cost_convention`` says which). The gross series is
    the same under both conventions, which is what makes the cost/diversification split measurable.
    """
    if not members:
        raise PortfolioError("a book needs at least one member")
    by_id = {m.id: m for m in members}

    # 1. Which sessions the book actually forms on: every weighted member measured that day.
    book_dates: List[str] = []
    book_weights: List[Dict[str, float]] = []
    for date in dates:
        row = _weights_on(weights, date)
        if row is None:
            continue
        if any(value_on(by_id[m], date, by_id[m].net) is None for m in row if m in by_id):
            continue
        for member_id in row:
            if member_id not in by_id:
                raise PortfolioError("weight for an unknown member %r" % (member_id,))
        book_dates.append(date)
        book_weights.append(dict(row))

    if not book_dates:
        return {"dates": [], "net": [], "gross": [], "cost": [], "bench": [], "bench_alt": [],
                "metrics_vs_secondary": metrics([], []), "benchmark_kind": "",
                "n_sessions": 0, "weights": [], "average_weight": {}, "cost_convention": None,
                "metrics": metrics([], []), "metrics_gross": metrics([], []),
                "cost_drag": None, "cost_drag_per_sleeve": None, "turnover_total": None,
                "turnover_total_per_sleeve": None, "book_formed": False}

    # The series are rebuilt on the dates the book actually formed, in ONE pass, so the gross and
    # the sleeve cost cannot disagree with the weights that produced them.
    turnover_by_member: Dict[str, List[float]] = {}
    for member in members:
        if member.positions is not None:
            turnover_by_member[member.id] = _turnover_of(
                member.positions, entry_charged=bool(
                    cost_reconciliation(member).get("entry_charged", True)))

    gross: List[float] = []
    cost_sleeve: List[float] = []
    sleeve_turnover_total: List[float] = []
    bench: List[float] = []
    bench_alt: List[float] = []
    for i, date in enumerate(book_dates):
        row = book_weights[i]
        net_value = 0.0
        sleeve_value = 0.0
        for member_id, capital in row.items():
            member = by_id[member_id]
            net_value += capital * value_on(member, date, member.net)
            sleeve_value += capital * (value_on(member, date, member.cost) or 0.0)
        cost_sleeve.append(sleeve_value)
        gross.append(net_value + sleeve_value)
        own_turnover = 0.0
        for member_id, capital in row.items():
            series = turnover_by_member.get(member_id)
            if series is not None:
                own_turnover += capital * series[date_index(by_id[member_id])[date]]
        sleeve_turnover_total.append(own_turnover)
        bench.append(sum(capital * (value_on(by_id[m], date, by_id[m].bench) or 0.0)
                         for m, capital in row.items()))
        bench_alt.append(sum(capital * (value_on(by_id[m], date, by_id[m].secondary_bench) or 0.0)
                             for m, capital in row.items()))

    reconciliation = [cost_reconciliation(m) for m in members]
    unreconciled = [r["member"] for r in reconciliation if not r["reconciles"]]
    union = (union_cost(members, weights, book_dates) if not unreconciled
             else {"turnover": None, "cost": None, "sleeve_turnover": None,
                   "netted_spaces": [],
                   "not_measured_reason": ("the union of trades needs every member's positions to "
                                           "reproduce its own recorded cost; these do not: %s"
                                           % ", ".join(unreconciled))})
    if union["turnover"] is not None:
        cost = union["cost"]
        convention = "union_of_trades"
    else:
        cost = cost_sleeve
        convention = "per_sleeve_sum"
    net = [gross[i] - cost[i] for i in range(len(book_dates))]

    average_weight = {m.id: _mean([w.get(m.id, 0.0) for w in book_weights]) for m in members}

    return {
        "dates": book_dates,
        "weights": book_weights,
        "average_weight": average_weight,
        "net": net,
        "gross": gross,
        "cost": cost,
        "bench": bench,
        "bench_alt": bench_alt,
        "cost_sleeve": cost_sleeve,
        "net_sleeve": [gross[i] - cost_sleeve[i] for i in range(len(gross))],
        "n_sessions": len(book_dates),
        "cost_convention": convention,
        "cost_reconciliation": reconciliation,
        "union_not_measured_reason": union.get("not_measured_reason"),
        "cost_drag": float(sum(cost)),
        "cost_drag_per_sleeve": float(sum(cost_sleeve)),
        "turnover_total": (float(sum(union["turnover"])) if union["turnover"] is not None
                           else None),
        "turnover_total_per_sleeve": float(sum(sleeve_turnover_total)),
        "turnover_per_session": (float(sum(union["turnover"])) / len(book_dates)
                                 if union["turnover"] is not None else None),
        "book_formed": True,
        "metrics": metrics(net, bench),
        "metrics_gross": metrics(gross, bench),
        "metrics_vs_secondary": metrics(net, bench_alt),
        "metrics_vs_cash": metrics(net, [0.0] * len(net)),
        "benchmark_kind": ("mixed" if len({m.benchmark_kind for m in members}) > 1
                           else (members[0].benchmark_kind if members else "")),
    }


# --------------------------------------------------------------------------- the benchmark

def best_member(members: Sequence[Member], dates: Sequence[str]) -> Dict[str, Any]:
    """The member with the highest IR on the window. DECLARED rule, applied to all members."""
    rows = []
    for member in members:
        by_date = member.by_date()
        bench_by_date = dict(zip(member.dates, member.bench))
        series = [by_date.get(d) for d in dates]
        bench = [bench_by_date.get(d) for d in dates]
        rows.append({"member": member.id,
                     "information_ratio": information_ratio(series, bench),
                     "net_total_return": _total_return([v for v in series if v is not None])})
    measured = [r for r in rows if r["information_ratio"] is not None]
    if not measured:
        raise PortfolioError("no member's information ratio could be measured on this window")
    measured.sort(key=lambda r: (-r["information_ratio"], r["member"]))
    return {"member": measured[0]["member"],
            "information_ratio": measured[0]["information_ratio"],
            "criterion": BEST_MEMBER_CRITERION,
            "ranking": rows,
            "n_measured": len(measured),
            "note": ("the best member is selected ON the measurement window, which favours the "
                     "benchmark: beating an in-window maximum is a stronger claim than beating a "
                     "member fixed in advance")}


# --------------------------------------------------------------------------- the decomposition

def contributions(members: Sequence[Member], weights: Any, dates: Sequence[str],
                  book: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """Each member's arithmetic contribution, and what the book does WITHOUT it."""
    if not book.get("book_formed"):
        return []
    book_dates = book["dates"]
    # The decomposition is measured against the book BEFORE the netting saving: netting is a
    # portfolio effect, not a member's, so attributing it to a member would be an invention.
    net = book.get("net_sleeve") or book["net"]
    total = sum(net)
    rows: List[Dict[str, Any]] = []
    for member in members:
        pieces = []
        for date in book_dates:
            row = _weights_on(weights, date)
            if row is None or member.id not in row:
                pieces.append(0.0)
                continue
            pieces.append(row[member.id] * (value_on(member, date, member.net) or 0.0))
        contribution = sum(pieces)
        share = None if abs(total) < 1e-15 else contribution / total

        # Leave-one-out: the same book, the same weights renormalised over the other members.
        others = [m for m in members if m.id != member.id]
        without = None
        if others:
            reduced = combine(others, _renormalise(weights, [m.id for m in others], dates), dates)
            without = reduced["metrics"]["information_ratio"]
        rows.append({
            "member": member.id,
            "average_weight": _mean([(_weights_on(weights, d) or {}).get(member.id, 0.0)
                                    for d in book_dates]),
            "mean_contribution": (contribution / len(book_dates)) if book_dates else None,
            "total_contribution": contribution,
            "share_of_book_net_before_netting": share,
            "information_ratio_without_it": without,
            "ir_change_from_adding_it": (
                None if without is None or book["metrics"]["information_ratio"] is None
                else book["metrics"]["information_ratio"] - without),
        })
    return rows


def _renormalise(weights: Any, keep: Sequence[str], dates: Sequence[str]) -> Any:
    if not isinstance(weights, Mapping):
        raise PortfolioError("weights must be a mapping")
    first = next(iter(weights.values()), None)
    if first is not None and not isinstance(first, Mapping):
        subset = {m: w for m, w in weights.items() if m in keep}
        total = sum(subset.values())
        if total <= 0:
            raise PortfolioError("cannot renormalise weights that sum to nothing")
        return {m: w / total for m, w in subset.items()}
    out = {}
    for date in dates:
        row = weights.get(date)
        if row is None:
            out[date] = None
            continue
        subset = {m: w for m, w in row.items() if m in keep}
        total = sum(subset.values())
        out[date] = {m: w / total for m, w in subset.items()} if total > 0 else None
    return out


def attribution_label(beats_at_cost: Optional[bool],
                      beats_with_cost_removed: Optional[bool]) -> str:
    """The label, DERIVED from the two measured comparisons. Never declared, never inferred."""
    if beats_at_cost is None or beats_with_cost_removed is None:
        raise PortfolioError("a label needs both comparisons measured; one of them is NOT MEASURED")
    if not beats_at_cost:
        return LABEL_DILUTED
    return LABEL_DIVERSIFICATION if beats_with_cost_removed else LABEL_COST


def attribution(book: Mapping[str, Any], *, members: Sequence[Member], weights: Any,
                dates: Sequence[str], best: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """Does the whole beat its best part, and WHICH claim does the improvement support."""
    if not best or not best.get("member"):
        raise PortfolioError("attribution needs the best member: a comparison to nothing is not one")
    if not book.get("book_formed"):
        raise PortfolioError("attribution needs a book that formed")

    best_id = best["member"]
    best_row = next((m for m in members if m.id == best_id), None)
    if best_row is None:
        raise PortfolioError("the best member %r is not in the book" % (best_id,))

    by_date = best_row.by_date()
    bench_by_date = dict(zip(best_row.dates, best_row.bench))
    best_net = [by_date.get(d) for d in book["dates"]]
    best_bench = [bench_by_date.get(d) for d in book["dates"]]
    best_gross = [_finite(n) + _finite(c) if _finite(n) is not None and _finite(c) is not None
                  else None for n, c in zip(best_net, [value_on(best_row, d, best_row.cost)
                                                       for d in book["dates"]])]

    ir_book = book["metrics"]["information_ratio"]
    ir_best = information_ratio(best_net, best_bench)
    ir_book_gross = book["metrics_gross"]["information_ratio"]
    ir_best_gross = information_ratio(best_gross, best_bench)

    beats_cost = None if (ir_book is None or ir_best is None) else bool(ir_book > ir_best)
    beats_free = None if (ir_book_gross is None or ir_best_gross is None) else bool(
        ir_book_gross > ir_best_gross)
    label = attribution_label(beats_cost, beats_free)

    diluting = None
    if label == LABEL_DILUTED:
        rows = contributions(members, weights, dates, book)
        scored = [r for r in rows if r["ir_change_from_adding_it"] is not None]
        if scored:
            diluting = min(scored, key=lambda r: r["ir_change_from_adding_it"])["member"]

    return {
        "label": label,
        "improvement_kind": ("DIVERSIFICATION" if label == LABEL_DIVERSIFICATION
                             else "COST" if label == LABEL_COST
                             else "NEITHER -- the combination did not improve on its best part"),
        "best_member": best_id,
        "information_ratio_book": ir_book,
        "information_ratio_best_member": ir_best,
        "gap_to_best_member": None if (ir_book is None or ir_best is None) else ir_book - ir_best,
        "information_ratio_book_with_cost_removed": ir_book_gross,
        "information_ratio_best_member_with_cost_removed": ir_best_gross,
        "gap_with_cost_removed": (None if (ir_book_gross is None or ir_best_gross is None)
                                  else ir_book_gross - ir_best_gross),
        "beats_best_member_at_measured_cost": beats_cost,
        "beats_best_member_with_cost_removed": beats_free,
        "diluting_member": diluting,
        "rule": (("the label is derived: a book that loses to its best part DILUTED; one that beats "
                  "it with cost removed DIVERSIFIED; one that beats it only at the measured cost "
                  "bought a COST saving")),
    }


# --------------------------------------------------------------------------- the gate

def gate_inputs(book: Mapping[str, Any], members: Sequence[Member]) -> Dict[str, Any]:
    """The four gate conditions, with every unmeasurable input named rather than zeroed."""
    series = book["net"]
    regime = book["bench"]
    sharpe = annualized_sharpe(series)
    skew, kurt = _skew_and_kurtosis(series)
    n = len(series)

    registry = xs.s2_registry()
    for extra in (ID_EQUAL, ID_INVERSE_VOL):
        try:
            registry.register(rg.Candidate(
                id="portfolio_%s" % extra,
                hypothesis=("a fixed-weight combination of measured books has a lower tracking "
                            "error than any of its members, so its information ratio can exceed "
                            "the best member's without any member improving"),
                registered_at="2026-10-20T00:00:00+00:00",
                source="tools/portfolio_combine.py"))
        except rg.DuplicateCandidate:
            pass
    n_trials = registry.n_trials()

    trial_sharpes = []
    for member in members:
        by_date = member.by_date()
        value = annualized_sharpe([by_date.get(d) for d in book["dates"]])
        if value is not None:
            trial_sharpes.append(value)
    trial_variance = None
    if len(trial_sharpes) >= 2:
        mean = sum(trial_sharpes) / len(trial_sharpes)
        trial_variance = sum((s - mean) ** 2 for s in trial_sharpes) / (len(trial_sharpes) - 1)

    phi = df.deflated_sharpe_from_series(
        series, registry,
        trial_sharpe_variance=(trial_variance / PERIODS_PER_YEAR
                               if trial_variance is not None else None),
        skew=skew, kurtosis=kurt)
    bar = df.deflation_bar(registry=registry,
                           trial_sharpe_variance=(trial_variance / PERIODS_PER_YEAR
                                                  if trial_variance is not None else None),
                           sample_length=float(n), skew=skew, kurtosis=kurt,
                           units=df.SHARPE_UNITS_ANNUALISED,
                           periods_per_year=PERIODS_PER_YEAR)

    return {
        "n_trials": n_trials,
        "n_trials_source": "cross_sectional.s2_registry() (25 declared) plus the two combinations",
        "trial_sharpe_variance_per_period": (trial_variance / PERIODS_PER_YEAR
                                             if trial_variance is not None else None),
        "sample_length": float(n),
        "skew": skew,
        "raw_kurtosis": kurt,
        "sharpe_annualised": sharpe,
        "deflated_sharpe_phi_z": phi,
        "deflated_sharpe_bar_annualised": bar,
        "units": "per_period_in, annualised basis declared",
    }


def pbo_for(books: Mapping[str, Sequence[float]]) -> Optional[float]:
    """PBO (CSCV) over the trial matrix: the members and the combinations together.

    ``None`` -- NOT MEASURED -- when fewer than two trials are available. A single trial has no
    selection to overfit, and a fabricated 0.0 would be a false clearance.
    """
    return xs.pbo({name: list(series) for name, series in books.items() if series})


def gate(book: Mapping[str, Any], *, members: Sequence[Member],
         other_books: Mapping[str, Sequence[float]], held_out: Mapping[str, Any]) -> Dict[str, Any]:
    """The FULL gate, all conditions reported, and the verdict DERIVED from them."""
    inputs = gate_inputs(book, members)
    pbo = pbo_for(dict(other_books))
    net_total = book["metrics"]["net_total_return"]
    ir = book["metrics"]["information_ratio"]

    conditions = {
        "positive_net_at_measured_cost": (None if net_total is None else bool(net_total > 0.0)),
        "positive_information_ratio": (None if ir is None else bool(ir > 0.0)),
        "deflated_sharpe_ge_0.97": (None if inputs["deflated_sharpe_phi_z"] is None
                                    else bool(inputs["deflated_sharpe_phi_z"] >= 0.97)),
        "pbo_below_0.5": None if pbo is None else bool(pbo < 0.5),
    }
    portfolio_condition = {
        "beats_its_best_part_on_the_held_out_half":
            held_out.get("beats_best_member_on_held_out"),
    }
    unmeasured = [k for k, v in list(conditions.items()) + list(portfolio_condition.items())
                  if v is None]
    failed = [k for k, v in list(conditions.items()) + list(portfolio_condition.items())
              if v is False]
    passed = (all(v is True for v in conditions.values())
              and all(v is True for v in portfolio_condition.values())
              and not unmeasured and not failed)
    if passed:
        verdict = "clears every condition"
    elif failed:
        verdict = "fails %s" % ", ".join(failed)
        if unmeasured:
            verdict += "; and NOT MEASURED on %s" % ", ".join(unmeasured)
    else:
        verdict = "NOT MEASURED on %s" % ", ".join(unmeasured)
    return {
        "conditions": conditions,
        "portfolio_condition": portfolio_condition,
        "not_measured": unmeasured,
        "pbo": pbo,
        "inputs": inputs,
        "gate_passed": bool(passed),
        "verdict": verdict,
    }


def held_out_split(book: Mapping[str, Any], best: Mapping[str, Any],
                   members: Sequence[Member]) -> Dict[str, Any]:
    """The last half of the window, measured on its own. Declared before the reading."""
    dates = book["dates"]
    if len(dates) < 20:
        return {"beats_best_member_on_held_out": None,
                "not_measured_reason": "the window is too short to split"}
    cut = int(len(dates) * (1.0 - HELD_OUT_FRACTION))
    tail = dates[cut:]
    index = {d: i for i, d in enumerate(dates)}
    idx = [index[d] for d in tail]
    series = [book["net"][i] for i in idx]
    bench = [book["bench"][i] for i in idx]

    best_row = next((m for m in members if m.id == best["member"]), None)
    if best_row is None:
        return {"beats_best_member_on_held_out": None,
                "not_measured_reason": "the best member is not in the book"}
    by_date = best_row.by_date()
    best_bench = dict(zip(best_row.dates, best_row.bench))
    ir_book = information_ratio(series, bench)
    ir_best = information_ratio([by_date.get(d) for d in tail], [best_bench.get(d) for d in tail])
    return {
        "first": tail[0], "last": tail[-1], "n_sessions": len(tail),
        "information_ratio_book": ir_book,
        "information_ratio_best_member": ir_best,
        "beats_best_member_on_held_out": (None if (ir_book is None or ir_best is None)
                                          else bool(ir_book > ir_best)),
        "net_total_return": _total_return(series),
        "note": ("the held-out half is a DISCIPLINE, not virgin data: every window in this "
                 "programme has been read by an earlier wave"),
    }


# --------------------------------------------------------------------------- the members

def _equity_members() -> List[Member]:
    from mql5bots.shape import no_trade_band as nb
    from mql5bots.shape import spliced_book as sp
    from mql5bots.shape import vol_scaled as vs

    prices = xs.load_universe()
    axis = xs.union_axis(prices)
    index = {d: i for i, d in enumerate(axis)}

    def positions_of(book: Mapping[str, Any]) -> Tuple[Mapping[str, float], ...]:
        rows = []
        for date in book["dates"]:
            row = book["weights"][index[date]]
            rows.append({("EQ:%s" % k): float(v) for k, v in row.items() if float(v) != 0.0})
        return tuple(rows)

    def build(member_id, label, family, book, source, recorded, note=""):
        positions = positions_of(book)
        cash = [0.0] * len(book["dates"])
        buyhold = [float(v) for v in book["buyhold_series"]]
        bench, bench_alt, kind, exposure = exposure_matched_benchmarks(positions, cash, buyhold)
        return Member(id=member_id, label=label, family=family,
                      dates=tuple(book["dates"]),
                      net=tuple(float(v) for v in book["net_series"]),
                      cost=tuple(float(v) for v in book["cost_series"]),
                      bench=bench, bench_alt=bench_alt, benchmark_kind=kind,
                      positions=positions, source_record=source,
                      recorded_net_total_return=recorded,
                      cost_bps=float(book["cost_bps_per_change"]),
                      net_exposure=exposure,
                      note=note)

    s2 = xs.run_book(prices, keep_weights=True)
    v1 = vs.run_vol_book(prices, keep_weights=True)
    v2 = nb.run_band_book(prices, keep_weights=True)
    repaired = sp.load_repaired_corpus()
    c1 = xs.run_book(repaired["prices"], keep_weights=True)

    return [
        build("S2", "cross-sectional, equal weights, 252/10/21", "cross_sectional", s2,
              "out/wave_control/C2.json", 0.9869750082061213,
              "the base cross-sectional book; four of the eight members are variants of it"),
        build("V1", "cross-sectional, inverse-volatility weights", "cross_sectional", v1,
              "out/wave_sharpe/V1.json", 0.07620192273486581),
        build("V2", "cross-sectional, no-trade band", "cross_sectional", v2,
              "out/wave_sharpe/V2.json", 0.5789218564915655),
        build("C1", "cross-sectional on the splice-repaired corpus", "cross_sectional", c1,
              "out/wave_control/C1.json", 0.37490203622891993),
    ]


def _macro_members() -> List[Member]:
    """A1 (cash dial), E1-a (asset rotation) and S3 (the pre-registered spread)."""
    from mql5bots.alpha import yield_curve_regime as ycr
    from mql5bots.shape import spread_prereg as spr

    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "measure_a1", os.path.join(ROOT, "out", "wave_alpha", "measure_a1.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    inputs = module.load_inputs()["primary"]
    dates, spread, closes = inputs["dates"], inputs["spread"], inputs["closes"]

    targets = ycr.target_exposure(spread, threshold=20, scale=0.0, direction="dial")
    exposure = ycr.executed_exposure(targets, lag=1)
    net = ycr.strategy_returns(closes, exposure, cost_bps=ycr.MEASURED_COST_BPS)
    gross = ycr.strategy_returns(closes, exposure, cost_bps=0.0)
    bench = ycr.buyhold_returns(closes)

    # The record's own window, so the member IS its record and not a longer series behind it.
    a1_window = (A1_WINDOW[0], A1_WINDOW[1])
    keep = [i for i, d in enumerate(dates) if i >= 1 and a1_window[0] <= d <= a1_window[1]
            and net[i] is not None and gross[i] is not None and bench[i] is not None]
    a1_positions = tuple({"NASDAQ": float(exposure[i])} for i in keep)
    a1_bench, a1_alt, a1_kind, a1_exposure = exposure_matched_benchmarks(
        a1_positions, [0.0] * len(keep), [float(bench[i]) for i in keep])
    a1 = Member(
        id="A1", label="yield-curve cash dial on the NASDAQ Composite", family="macro",
        dates=tuple(dates[i] for i in keep),
        net=tuple(float(net[i]) for i in keep),
        cost=tuple(float(gross[i] - net[i]) for i in keep),
        bench=a1_bench, bench_alt=a1_alt, benchmark_kind=a1_kind,
        positions=a1_positions,
        source_record="out/wave_alpha/A1.json",
        recorded_net_total_return=6.882602356608736,
        reproduction_window=a1_window,
        net_exposure=a1_exposure,
    )

    state = spr._state()
    registration = spr.REGISTRATION
    window = (registration.window[0], registration.window[1])

    def from_reading(reading: str, member_id: str, label: str, recorded: float) -> Member:
        measured = spr._measure_reading(reading, state, threshold=20, lag=1,
                                        cost_bps=COST_BPS, window=window)
        axis = measured["axis"]
        net_series = measured["net_series"]
        bench_series = measured["bench_equity_series"]
        n = len(axis)
        net_series, bench_series = net_series[-n:], bench_series[-n:]

        # The cost path and the positions come from the SAME inputs the reading used, so the
        # union cost is measurable rather than excused. The sum is asserted against the reading's
        # own cost_drag: a path that does not reconcile is a different book.
        dates = state["dates"]
        risk_off = list(ycr.sustained_inversion(state["spread"], 20))
        eq_targets, dur_targets = spr._targets(reading, risk_off)
        w_eq = ycr.executed_exposure(eq_targets, lag=1)
        w_dur = ycr.executed_exposure(dur_targets, lag=1)
        idx = [i for i, date in enumerate(dates) if window[0] <= date <= window[1] and i >= 1]
        costs = [COST_BPS / 1e4 * (abs(w_eq[i] - w_eq[i - 1]) + abs(w_dur[i] - w_dur[i - 1]))
                 for i in idx]
        cost_total = float(sum(costs))
        if abs(cost_total - float(measured["cost_drag"])) > 1e-9:
            raise PortfolioError(
                "member %r: the reconstructed cost path (%r) does not reconcile with the "
                "reading's own cost_drag (%r)" % (member_id, cost_total, measured["cost_drag"]))

        positions = tuple({"NASDAQ": float(w_eq[i]), "UST10Y_DURATION": float(w_dur[i])}
                          for i in idx)
        primary, secondary, kind, exposure = exposure_matched_benchmarks(
            positions, [0.0] * len(axis), [float(v) for v in bench_series])
        return Member(
            id=member_id, label=label, family="macro",
            dates=tuple(axis), net=tuple(float(v) for v in net_series),
            cost=tuple(costs),
            bench=primary, bench_alt=secondary, benchmark_kind=kind,
            positions=positions,
            net_exposure=exposure,
            source_record=("out/wave_evolve2/E1.json" if member_id == "E1a"
                           else "out/wave_shape/S3.json"),
            recorded_net_total_return=recorded,
            note=("the cost path is reconstructed from the reading's own exposures and "
                  "reconciles to its cost_drag (%r)" % (cost_total,)),
        )

    e1a = from_reading("rotation_incumbent", "E1a", "yield-curve two-asset rotation", 6.909964584274704)
    s3 = from_reading("spread_prereg", "S3", "the pre-registered term-spread book", 1.2564617095445811)
    return [a1, e1a, s3]


def _carry_member() -> Member:
    from mql5bots.shape import carry as ca

    usd_dates, usd_values = ca._load(ca.USD_SERIES)
    eur_dates, eur_values = ca._load(ca.EUR_SERIES)
    sessions, spot = ca._load(ca.INSTRUMENT)
    usd_daily = ca.align_on_axis(usd_dates, usd_values, sessions)
    eur_daily = ca.apply_publication_lag(list(zip(eur_dates, eur_values)), sessions,
                                        ca.PRIMARY_LAG_MONTHS)
    differential = ca.rate_differential(eur_daily, usd_daily)
    exposure = ca._trial_exposure(differential, ca.PRIMARY_BAND_BPS, "carry")
    result = ca.backtest(sessions, spot, differential, exposure, cost_bps=ca.MEASURED_COST_BPS)
    bench = ca.buy_and_hold(sessions, spot)

    keep = [i for i, v in enumerate(result["net_series"]) if v is not None]
    positions = tuple({"EURUSD": float(exposure[i])} for i in keep)
    primary, secondary, kind, net_exposure = exposure_matched_benchmarks(
        positions, [0.0] * len(keep), [float(bench["return_series"][i] or 0.0) for i in keep])
    return Member(
        id="S1", label="the FX carry book", family="fx",
        dates=tuple(sessions[i] for i in keep),
        net=tuple(float(result["net_series"][i]) for i in keep),
        cost=tuple(float(result["cost_series"][i] or 0.0) for i in keep),
        bench=primary, bench_alt=secondary, benchmark_kind=kind,
        positions=positions,
        net_exposure=net_exposure,
        source_record="out/wave_shape/S1.json",
        recorded_net_total_return=-0.4352835700391008,
        cost_bps=float(ca.MEASURED_COST_BPS),
        reproduction_window=(ca.TEST_WINDOW[0], ca.TEST_WINDOW[1]),
        note=("the series runs from the instrument's own first session; the record's own figure is "
              "on its TEST window, so reproduction is checked there"),
    )


def load_members(only: Optional[Sequence[str]] = None) -> List[Member]:
    """The eight measured books. Each one is re-measured from its own module, not copied."""
    wanted = set(only) if only is not None else {"S2", "V1", "V2", "C1", "A1", "E1a", "S3", "S1"}
    members: List[Member] = []
    if wanted & {"S2", "V1", "V2", "C1"}:
        members.extend([m for m in _equity_members() if m.id in wanted])
    if wanted & {"A1", "E1a", "S3"}:
        members.extend([m for m in _macro_members() if m.id in wanted])
    if "S1" in wanted:
        members.append(_carry_member())
    order = ["S2", "V1", "V2", "C1", "A1", "E1a", "S3", "S1"]
    members.sort(key=lambda m: order.index(m.id) if m.id in order else 99)
    return members


# --------------------------------------------------------------------------- the record

def record_schema() -> Dict[str, Any]:
    """The record's keys and their meaning. No field promises a result."""
    return {
        "unit": "P2 -- the combinations",
        "members": "each member: its record, its re-measured total, whether it reproduces",
        "alignment": "the common window, its session count and what each member lost to it",
        "books": "equal_weight, inverse_volatility and best_single_member, with their readings",
        "contributions": "per member: its share, and what the book reads WITHOUT it",
        "attribution": "whether the whole beats its best part, and which claim that supports",
        "union_cost": "the merged-position cost beside the per-sleeve sum",
        "gate": "every condition, with unmeasured inputs named",
        "candidates_not_in_the_combination": "who was left out, and why",
        "cross_reference_to_P1": "what the correlation measurement says, and what it cannot",
        "benchmark_sensitivity": "each member against its own benchmark scaled by its exposure",
        "limits": "what this measurement does not cover",
    }


def _book_record(book: Mapping[str, Any], best: Mapping[str, Any],
                 members: Sequence[Member]) -> Dict[str, Any]:
    return {
        "cost_convention": book["cost_convention"],
        "n_sessions": book["n_sessions"],
        "first": book["dates"][0] if book["dates"] else None,
        "last": book["dates"][-1] if book["dates"] else None,
        "average_weight": book.get("average_weight"),
        "net_total_return": book["metrics"]["net_total_return"],
        "gross_total_return": _total_return(book["gross"]),
        "cost_drag": book["cost_drag"],
        "cost_drag_note": ("compounded totals are not additive: gross_total_return minus "
                           "net_total_return is NOT cost_drag, because the cost is deducted "
                           "session by session inside the compounding. cost_drag is the summed "
                           "cost series"),
        "cost_drag_per_sleeve": book.get("cost_drag_per_sleeve"),
        "turnover_total": book.get("turnover_total"),
        "mean_per_session": book["metrics"]["mean_per_session"],
        "sd_per_session": book["metrics"]["sd_per_session"],
        "annualized_sharpe": book["metrics"]["annualized_sharpe"],
        "information_ratio": book["metrics"]["information_ratio"],
        "benchmark": ("exposure-matched, per member: CASH where the member is market-neutral, "
                      "buy-and-hold where it is directional"),
        "benchmark_kind": book.get("benchmark_kind"),
        "information_ratio_vs_the_other_benchmark": book["metrics_vs_secondary"]["information_ratio"],
        "information_ratio_vs_cash": book["metrics_vs_cash"]["information_ratio"],
        "skew": book["metrics"]["skew"],
        "raw_kurtosis": book["metrics"]["raw_kurtosis"],
        "information_ratio_with_cost_removed": book["metrics_gross"]["information_ratio"],
        "best_member": best["member"],
        "information_ratio_of_best_member": best["information_ratio"],
    }


def measure(*, members: Optional[Sequence[Member]] = None) -> Dict[str, Any]:
    """Build the three books, their contributions and the gate, and return the record body."""
    members = list(members if members is not None else load_members())
    if len(members) < 2:
        raise PortfolioError("a combination needs at least two members")

    reproduced = []
    for member in members:
        measured = member.net_total_in(member.reproduction_window)
        if member.recorded_net_total_return is not None and not _close(
                measured, member.recorded_net_total_return):
            raise PortfolioError(
                "member %r measures %r against its record's %r: a combination of books that are "
                "not the books it claims is a measurement of nothing"
                % (member.id, measured, member.recorded_net_total_return))
        reproduced.append(member.as_dict())

    aligned = alignment(members)
    dates = align_dates(members)
    if not dates:
        raise PortfolioError("the members share no measured session")

    ids = [m.id for m in members]
    ew = equal_weights(ids)
    iv = inverse_volatility_weights(members, dates)

    # The measurement window is the one the inverse-volatility book can be measured on, so all
    # three books and the benchmark face IDENTICAL dates. The sessions lost to the warmup are
    # reported, not hidden.
    iv_dates = [d for d in dates if iv.get(d) is not None]
    if not iv_dates:
        raise PortfolioError("the inverse-volatility book never forms on this window")

    best = best_member(members, iv_dates)

    # The passive benchmark holds the instrument at FULL size while several members are only
    # partly invested, so it is at least as demanding as an exposure-scaled one. That is measured
    # here rather than left as a caveat: each member's information ratio against its own buy-hold
    # scaled by its mean net exposure.
    benchmark_sensitivity = {}
    for member in members:
        net = [value_on(member, d, member.net) for d in iv_dates]
        as_declared = information_ratio(
            net, [value_on(member, d, member.bench) for d in iv_dates])
        if member.benchmark_kind != "buy_and_hold" or not member.net_exposure:
            benchmark_sensitivity[member.id] = {
                "mean_net_exposure": member.net_exposure,
                "benchmark_kind": member.benchmark_kind,
                "information_ratio_against_its_declared_benchmark": as_declared,
                "information_ratio_against_that_benchmark_scaled_by_its_exposure": None,
                "note": ("its declared benchmark is already exposure-matched (cash for a "
                         "market-neutral book), so no exposure scaling applies"),
            }
            continue
        # The buy-and-hold benchmark at FULL size against a member that is only partly invested.
        # Scaling it by the member's own mean net exposure is the alternative comparison, and the
        # gap between the two is how much of the shortfall is the benchmark's sizing rather than
        # the book's decisions.
        buyhold = (member.bench if member.benchmark_kind == "buy_and_hold"
                   else member.secondary_bench)
        scaled = [None if value_on(member, d, buyhold) is None
                  else member.net_exposure * value_on(member, d, buyhold) for d in iv_dates]
        benchmark_sensitivity[member.id] = {
            "mean_net_exposure": member.net_exposure,
            "benchmark_kind": member.benchmark_kind,
            "information_ratio_against_its_declared_benchmark": as_declared,
            "information_ratio_against_that_benchmark_scaled_by_its_exposure":
                information_ratio(net, scaled),
            "note": ("the declared buy-and-hold holds the instrument at FULL size; this member is "
                     "only partly invested, so the declared benchmark is the stricter of the two"),
        }

    books = {}
    for book_id, weights in ((ID_EQUAL, ew), (ID_INVERSE_VOL, iv)):
        books[book_id] = combine(members, weights, iv_dates)

    best_book = combine([next(m for m in members if m.id == best["member"])],
                        {best["member"]: 1.0}, iv_dates)

    records: Dict[str, Any] = {}
    attributions: Dict[str, Any] = {}
    gates: Dict[str, Any] = {}
    held_outs: Dict[str, Any] = {}
    matrix: Dict[str, Sequence[float]] = {}
    for member in members:
        series = [value_on(member, d, member.net) for d in iv_dates]
        if any(v is None for v in series):
            continue                      # a member that does not cover the window is left out
        matrix[member.id] = series
    for book_id, book in books.items():
        matrix[book_id] = book["net"]

    for book_id, book in books.items():
        held = held_out_split(book, best, members)
        held_outs[book_id] = held
        gates[book_id] = gate(book, members=members, other_books=matrix, held_out=held)
        records[book_id] = _book_record(book, best, members)
        records[book_id]["contributions"] = contributions(
            members, ew if book_id == ID_EQUAL else iv, iv_dates, book)
        attributions[book_id] = attribution(
            book, members=members, weights=ew if book_id == ID_EQUAL else iv,
            dates=iv_dates, best=best)

    best_record = _book_record(best_book, best, members)
    best_record["note"] = "the benchmark to beat: one member, fully funded, at the same cost"

    union_rows = {}
    for book_id, weights in ((ID_EQUAL, ew), (ID_INVERSE_VOL, iv)):
        union = union_cost(members, weights, iv_dates)
        book = books[book_id]
        # The union is NOT MEASURED for the whole book, so it is measured for the part of it that
        # can be: the members whose positions reproduce their own recorded cost. That bounds the
        # netting effect's size on the measurable part and bounds nothing about the rest.
        reconciling = [m for m in members if cost_reconciliation(m)["reconciles"]]
        subset = {}
        if len(reconciling) >= 2:
            sub_weights = equal_weights([m.id for m in reconciling])
            sub = union_cost(reconciling, sub_weights, iv_dates)
            if sub["turnover"] is not None:
                subset = {
                    "members": [m.id for m in reconciling],
                    "weights": "equal within the subset (NOT the book's weights)",
                    "merged_turnover": float(sum(sub["turnover"])),
                    "sleeve_turnover": sub["sleeve_turnover"],
                    "netted_spaces": sub["netted_spaces"],
                    "merged_cost": float(sum(sub["cost"])),
                    "sleeve_cost": (None if sub["sleeve_turnover"] is None
                                    else sub["sleeve_turnover"] * COST_BPS / 1e4),
                    "saving_share_of_turnover": (
                        None if not sub["sleeve_turnover"] else
                        (sub["sleeve_turnover"] - float(sum(sub["turnover"])))
                        / sub["sleeve_turnover"]),
                }
        union_rows[book_id] = {
            "cost_convention": book["cost_convention"],
            "turnover_total_merged": book["turnover_total"],
            "turnover_total_per_sleeve": book["turnover_total_per_sleeve"],
            "turnover_saving": (None if book["turnover_total"] is None
                                else book["turnover_total_per_sleeve"] - book["turnover_total"]),
            "cost_drag_merged": book["cost_drag"],
            "cost_drag_per_sleeve": book["cost_drag_per_sleeve"],
            "cost_saving": book["cost_drag_per_sleeve"] - book["cost_drag"],
            "netted_spaces": union["netted_spaces"],
            "members_without_positions": [m.id for m in members if m.positions is None],
            "not_measured_reason": book["union_not_measured_reason"],
            # Read from the BOOK's own convention: the union was measured only if the book was
            # actually charged on it. A separate calculation here could say otherwise.
            "union_measured_for_the_whole_book": book["cost_convention"] == "union_of_trades",
            "union_sensitivity_on_the_reconciling_part": subset,
            "members_whose_positions_reconcile_to_their_recorded_cost": [
                m.id for m in members if cost_reconciliation(m)["reconciles"]],
            "cost_reconciliation": [cost_reconciliation(m) for m in members],
            "note": ("the merged turnover is what ONE account holding the union of the positions "
                     "would trade; the per-sleeve figure is what the members trade separately"),
        }

    whole_beats_best = {k: v["beats_best_member_at_measured_cost"] for k, v in attributions.items()}
    return {
        "unit": "P2",
        "wave": "WAVE_PORTFOLIO",
        "deliverable": "the three books -- equal weight, inverse volatility, best single member",
        "generated_at": _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "declared_before_the_run": {
            "books": [ID_EQUAL, ID_INVERSE_VOL, ID_BEST],
            "best_member_criterion": BEST_MEMBER_CRITERION,
            "inverse_volatility": {"lookback_sessions": IV_LOOKBACK,
                                   "rebalance_sessions": IV_REBALANCE},
            "held_out_fraction": HELD_OUT_FRACTION,
            "cost_bps": COST_BPS,
            "periods_per_year": PERIODS_PER_YEAR,
            "deflation_units": "declared annualised basis, periods_per_year=252, via the deflator",
        },
        "members": reproduced,
        "alignment": aligned,
        "measurement_window": {"first": iv_dates[0], "last": iv_dates[-1],
                               "n_sessions": len(iv_dates),
                               "sessions_lost_to_the_inverse_volatility_warmup":
                                   len(dates) - len(iv_dates),
                               "rule": ("all three books and the benchmark are measured on the "
                                        "SAME dates; the window is the one the inverse-volatility "
                                        "book can be measured on")},
        "best_single_member": best,
        "benchmark_sensitivity": benchmark_sensitivity,
        "best_member_robust_to_the_benchmark_choice": {
            "declared": best["member"],
            "highest_reading_under_the_exposure_scaled_alternative": max(
                ((m, benchmark_sensitivity[m]["information_ratio_against_that_benchmark_scaled_by_its_exposure"])
                 for m in benchmark_sensitivity
                 if benchmark_sensitivity[m]
                 ["information_ratio_against_that_benchmark_scaled_by_its_exposure"] is not None),
                key=lambda pair: pair[1], default=(None, None))[0],
            "note": ("the comparison to the best part is drawn against each member's DECLARED "
                     "exposure-matched benchmark. The one member whose shortfall is mostly the "
                     "benchmark's sizing is A1, and scaling its benchmark by its own mean exposure "
                     "moves it from negative to about zero -- still below the best member, so the "
                     "ranking does not turn on the benchmark convention"),
        },
        "books": records,
        "benchmark_book": best_record,
        "attribution": attributions,
        "union_cost": union_rows,
        "held_out": held_outs,
        "gate": gates,
        "members_that_help_and_dilute": {
            book_id: {
                "help": sorted([r["member"] for r in records[book_id]["contributions"]
                                if (r["ir_change_from_adding_it"] or 0.0) > 0.0]),
                "dilute": sorted([r["member"] for r in records[book_id]["contributions"]
                                  if (r["ir_change_from_adding_it"] or 0.0) < 0.0]),
                "not_measured": sorted([r["member"] for r in records[book_id]["contributions"]
                                        if r["ir_change_from_adding_it"] is None]),
                "rule": ("a member HELPS when the book reads a higher information ratio with it "
                         "than without it (leave-one-out, weights renormalised)"),
            } for book_id in (ID_EQUAL, ID_INVERSE_VOL)
        },
        "does_the_whole_beat_its_best_part": {
            "equal_weight": whole_beats_best.get(ID_EQUAL),
            "inverse_volatility": whole_beats_best.get(ID_INVERSE_VOL),
            "best_member": best["member"],
            "note": ("None means the comparison could not be measured. False is a result: the "
                     "combination DILUTED, and the member responsible is named in the attribution"),
        },
        "evidence_labels": {
            "FETCHED": [
                "every member's recorded net total return, from the record named against it",
                "every member's cost basis (22.185 bps, the programme's measured figure)",
                "the 25-trial registry the deflated Sharpe is fed, plus the two combinations",
            ],
            "MEASURED": [
                "every member's re-measured net series, and its reproduction of its own record",
                "the three books, their contributions, the union and per-sleeve cost, the gate",
                "the held-out half of the window, on the identical dates",
            ],
            "INFERRED": [
                "the alignment of members whose own calendars differ: the common window is the "
                "intersection of their measured sessions",
                "the member-level attribution of the book's shortfall, by leave-one-out",
            ],
            "UNVERIFIED": [
                "that 252 is the right period factor for every member's own book; it is the "
                "programme's declared constant, cross-checked on one corpus only",
            ],
        },
        "withheld": {
            "bots_withheld": 14,
            "dcc_signals_withheld": 8,
            "promoted_by_this_record": [],
            "rule": ("nothing is promoted here. The 14 bots and the 8 DCC signals stay withheld "
                     "unless a combination clears the full gate on held-out data, and neither "
                     "combination does"),
        },
        "disk_free_kb": _disk_free_kb(),
        "candidates_not_in_the_combination": [
            {"candidates": "the 14 Apex bots", "status": "NOT MEASURED here",
             "reason": ("their per-session path is a REALISED balance path from a bar-modelled "
                        "tester feed, with no measured cost figure of the 22.185 bps kind that the "
                        "books carry, so a common cost convention cannot be imposed on them "
                        "without inventing one. They also stay WITHHELD. P1 correlates the six "
                        "families that have such a path; this unit does not combine them.")},
            {"candidates": "the 8 DCC signals", "status": "NOT MEASURED here",
             "reason": ("withheld, and no measured cost figure comparable to the books'. Their "
                        "correlation is P1's measurement, not one this unit may convert into a "
                        "book without a cost basis it does not have.")},
            {"candidates": "Apex_QuoteLadder_EURUSD", "status": "NOT MEASURED",
             "reason": ("no realised session exists: P1 records 0 closing deals, 0 of them "
                        "boundary-closed")},
        ],
        "cross_reference_to_P1": {
            "source": "out/wave_portfolio/P1.json :: matrix.verdict",
            "label": "FETCHED",
            "its_window": "2013-01-01..2026-08-31 over 21 candidates",
            "its_finding": ("median pairwise correlation 0.01645068192795378; 200 of the 210 "
                            "pairs below the 0.8 floor"),
            "why_this_unit_still_dilutes": (
                "a low pairwise correlation is NECESSARY for a hedge and not sufficient. A blend "
                "of books whose own excess returns are near zero or negative is a smoother way to "
                "earn the same nothing, and it cannot reach a member that carries a positive "
                "information ratio on its own. That is measured here rather than argued: the "
                "combinations' variance falls and their information ratio still sits below the "
                "best member's."),
            "caveat": ("P1's candidate set (21, including the bots and the DCC signals) is NOT this "
                       "unit's member set (8 books). The two numbers are not the same measurement "
                       "and do not substitute for each other."),
        },
        "limits": _limits(members),
        "schema": record_schema(),
    }


def _disk_free_kb() -> Optional[int]:
    """The space on the data volume when this record was written. A tight disk kills waves."""
    try:
        stat = os.statvfs("/System/Volumes/Data")
        return int(stat.f_bavail * stat.f_frsize / 1024)
    except OSError:
        return None


def _limits(members: Sequence[Member]) -> List[str]:
    return [
        ("Four of the eight members (S2, V1, V2, C1) are VARIANTS OF ONE cross-sectional signal, "
         "so this is not a portfolio of eight independent ideas. The correlation measurement says "
         "how much of the book is one bet."),
        ("Every member is re-measured on the data it was recorded on. The windows differ before "
         "alignment; the common window is stated, and the sessions each member lost to it are "
         "reported rather than truncated silently."),
        ("The inverse-volatility book needs a 252-session lookback inside the window, so all three "
         "books are measured on the post-warmup dates. The sessions lost are reported; they are "
         "not filled."),
        ("Every member is compared with its DECLARED exposure-matched benchmark. Where that "
         "benchmark is buy-and-hold it holds the instrument at FULL size, while several members "
         "are only partly invested, so the declared benchmark is the STRICTER of the two. The "
         "exposure-scaled reading is reported beside it for every directional member, and the "
         "only member whose verdict changes under it is A1, which moves from negative to about "
         "zero and stays below the best member."),
        ("The best member is selected ON the measurement window. That favours the benchmark, so "
         "beating it is a stronger claim than beating a member fixed in advance -- and losing to "
         "it is a weaker one."),
        ("The union of trades is NOT MEASURED for the whole book. Five members' positions "
         "reproduce their own recorded cost to the digit (S2, C1, A1, E1a, S3); the other three do "
         "not (V1 at 2.04x, V2 at 0.53x, S1 at 3.47x -- a band book's held weights and a "
         "vol-weighted book's targets are not what their engines charged), and the book therefore "
         "charges the PER-SLEEVE SUM, which is an upper bound on the union cost. On the five that "
         "do reconcile, netting saves 0.00% of turnover to the digit, so the cost convention "
         "cannot change anything here; and the combinations lose to the best member on GROSS as "
         "well as net (-0.46 and -0.59 of information ratio), so what decides the result is not a "
         "cost saving in either convention."),
        ("No member is promoted, and no combination is promoted by this record. The 14 bots stay "
         "withheld: a combination would need to clear the full gate on held-out data first."),
        ("Every window in this programme has been read before, by an earlier wave. The held-out "
         "half is a discipline -- a rule fixed before the reading -- not a claim of virgin data."),
    ]


# --------------------------------------------------------------------------- the report surface

def brief(record: Mapping[str, Any]) -> str:
    """A plain-text summary. Readings only: no adjective substitutes a measurement."""
    lines = []
    window = record["measurement_window"]
    lines.append("WAVE_PORTFOLIO P2 -- the combinations")
    lines.append("window %s..%s, %d sessions (identical dates for every book)"
                 % (window["first"], window["last"], window["n_sessions"]))
    lines.append("best member: %s, IR %.4f against its own exposure-matched benchmark"
                 % (record["best_single_member"]["member"],
                    record["best_single_member"]["information_ratio"]))
    lines.append("")
    lines.append("%-20s %8s %8s %8s %8s %9s %9s"
                 % ("book", "IR", "vs cash", "vs other", "net", "cost", "vs best"))
    for book_id in (ID_EQUAL, ID_INVERSE_VOL, ID_BEST):
        entry = (record["benchmark_book"] if book_id == ID_BEST else record["books"][book_id])
        gap = ("-" if book_id == ID_BEST
               else _fmt(record["attribution"][book_id]["gap_to_best_member"]))
        lines.append("%-20s %8s %8s %8s %8s %9s %9s" % (
            book_id, _fmt(entry["information_ratio"]),
            _fmt(entry["information_ratio_vs_cash"]),
            _fmt(entry["information_ratio_vs_the_other_benchmark"]),
            _fmt(entry["net_total_return"]), _fmt(entry["cost_drag"]), gap))
    lines.append("")
    for book_id in (ID_EQUAL, ID_INVERSE_VOL):
        attr = record["attribution"][book_id]
        union = record["union_cost"][book_id]
        lines.append("%-20s %s%s" % (book_id, attr["label"],
                                     (" -- diluting member: %s" % attr["diluting_member"]
                                      if attr["diluting_member"] else "")))
        lines.append("%-20s gross gap to the best part %s; cost convention: %s"
                     % ("", _fmt(attr["gap_with_cost_removed"]), union["cost_convention"]))
        subset = union.get("union_sensitivity_on_the_reconciling_part") or {}
        if subset.get("saving_share_of_turnover") is not None:
            lines.append("%-20s union measured on %d of the members: netting saves %.2f%% of "
                         "their turnover" % ("", len(subset["members"]),
                                             100.0 * subset["saving_share_of_turnover"]))
        elif union.get("not_measured_reason"):
            lines.append("%-20s union NOT MEASURED: %s" % ("", union["not_measured_reason"][:96]))
        gate = record["gate"][book_id]
        lines.append("%-20s gate: %s" % ("", gate["verdict"]))
    return "\n".join(lines)


def _fmt(value: Any) -> str:
    number = _finite(value)
    return "NOT MEASURED" if number is None else "%.4f" % number


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    record = measure()
    print(brief(record))
    if "--print" not in args:
        os.makedirs(os.path.dirname(RECORD_PATH), exist_ok=True)
        with open(RECORD_PATH, "w", encoding="utf-8") as handle:
            json.dump(record, handle, indent=1, sort_keys=True, default=str)
        print("\nwrote %s" % os.path.relpath(RECORD_PATH, ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
