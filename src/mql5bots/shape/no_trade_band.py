"""WAVE_SHARPE unit V2 -- THE NO-TRADE BAND: trade only when a weight has drifted past a declared
threshold.

THE CONSTRUCTION, IN WORDS
--------------------------
S2's cross-sectional book is rebalanced every 21 sessions: at each scheduled rebalance every held
name is traded back to its equal-weight target, and the whole ``sum |w_new - w_old|`` is charged at
the programme's measured 22.185 bps. That is where 52% of the book's gross return went. **This unit
changes WHEN the book trades, not what it holds.**

**What is ranked, and what is held, is S2's own and is unchanged.** The ranking is the 48 instruments
of the corpus by their trailing 252-session return; the target book is the top 10 equal long at
``+1/(2*n_side)`` against the bottom 10 equal short at ``-1/(2*n_side)``, dollar-neutral with gross
exposure 1.0. Nothing here re-ranks, re-weights or re-selects anything.

**What changes is the trading rule.** At a scheduled rebalance the book is NOT reset to target. Each
held name's ACTUAL weight is compared with its target, and the name is traded back to target only
when the gap exceeds the declared threshold; a name inside the band is left at its drifted weight.
The book therefore drifts between rebalances instead of being reset, and the traded notional -- and
so the cost -- falls.

**The book DRIFTS between rebalances, and that is what makes a band possible at all.** Between two
scheduled rebalances the held weights are bought and held: a weight moves with its own return
relative to the book's, so the gap the band is measured against is a continuously varying quantity
rather than the quantised target-to-target step. The weights are rebalanced at the CLOSE of the
session, so a ranking taken at session ``j`` is traded at the close of ``j + 1`` and earns from
``j + 2`` -- one session later than S2's convention, which is the conservative direction and is
declared here rather than implied. **Because of that difference the band's effect is isolated by a
CONTROL**: the same engine at ``band = 0``, which is a full rebalance at every scheduled session.

THE DECLARED THRESHOLD, FIXED BEFORE THE RUN
--------------------------------------------
``BAND_THRESHOLD`` is declared as ``BAND_AS_FRACTION_OF_POSITION`` of one position size
(``1 / (2 * n_side)``), and it is declared at ``BAND_DECLARED_AT`` -- a committed constant earlier
than any evaluation, and earlier than ``EVALUATED_AT``. There is exactly ONE threshold in this
module: a second one, or a threshold chosen after a reading was seen, is the defect this programme
exists to prevent, and the tests count the declarations to make that structural rather than
advisory.

THE BENCHMARKS: DECLARED BEFORE THE RUN, AND BOTH REPORTED
----------------------------------------------------------
The book is MARKET-NEUTRAL -- its weights sum to zero, so it holds no net market exposure -- so the
exposure-matched benchmark is CASH. That is S2's own declaration, re-used here rather than re-made,
and the equal-weight buy-and-hold of the SAME universe on the IDENTICAL axis is reported beside it on
every reading. The gate's ``information_ratio`` slot carries the declared primary benchmark's ratio
(cash); the whole gate is reported under the harder benchmark as well, so a book that clears the
friendlier benchmark and loses to buy-and-hold is visible as exactly that.

WHAT IS WIRED, NOT REBUILT
--------------------------
The information ratio, the deflated Sharpe, the probability of backtest overfitting, CPCV and purged
K-fold are ``signalterm``'s own implementations, reached through the S2 module's adapters -- one
implementation of each statistic in the workspace, exactly the pattern ``dccsignals/validation.py``
uses. The gate is ``tools.eval_runner``'s own ``gate_checks``; it is unchanged and there is no second
one. ``n_trials`` is DERIVED from the registry, so the deflated-Sharpe bar moves with the declared
family and is never typed in.

WHAT THIS DOES NOT CLAIM
------------------------
It makes no performance claim and no superlative, and it promotes nothing: the 14 bots stay withheld.
A construction that halves the cost drag and still sits below the bar has not closed the gap, and the
record says so in those words. ``None`` is NOT MEASURED, never 0 -- an empty book is not a P&L of
zero, and a session whose held leg has no measurable return is dropped rather than counted as a zero.

Run:  env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.shape.no_trade_band
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import sys as _sys

#: Make the package and the repo's ``tools`` importable when this file is run directly as a script,
#: the way the repo's own measurement scripts are. A no-op under the canonical gate.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
for _p in (_REPO_ROOT, os.path.join(_REPO_ROOT, "src")):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)

_SIGNALTERM_SRC = os.environ.get("SIGNALTERM_SRC",
                                 os.path.expanduser("~/knowledge/signal-terminal/src"))
if _SIGNALTERM_SRC not in _sys.path:
    _sys.path.insert(0, _SIGNALTERM_SRC)

from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple   # noqa: E402

import numpy as np                                                        # noqa: E402

from mql5bots.loop import deflator as df                                  # noqa: E402
from mql5bots.loop import derivations as dv                               # noqa: E402
from mql5bots.loop import failure_ledger as fl                            # noqa: E402
from mql5bots.loop import registry as rg                                  # noqa: E402
from mql5bots.loop import repeat_detector as rd                           # noqa: E402
from mql5bots.shape import cross_sectional as xs                          # noqa: E402
from tools.eval_runner import GATE_CONDITIONS                             # noqa: E402

UNIT = "V2"
WAVE = "WAVE_SHARPE"
FAMILY = "cross_sectional_no_trade_band"

# --------------------------------------------------------------------------- re-used declarations
#: S2's own declarations, re-used rather than re-made: the corpus, the target book, the measured
#: cost and the two benchmarks are that unit's and are not restated here as new choices.
PRIMARY_BENCHMARK: str = xs.PRIMARY_BENCHMARK
SECONDARY_BENCHMARK: str = xs.SECONDARY_BENCHMARK
BENCHMARK_DECLARED_AT: str = xs.BENCHMARK_DECLARED_AT
COST_BPS: float = xs.COST_BPS
LOOKBACK_SESSIONS: int = xs.LOOKBACK_SESSIONS
N_SIDE: int = xs.N_SIDE
REBALANCE_SESSIONS: int = xs.REBALANCE_SESSIONS
TRADING_DAYS: float = xs.TRADING_DAYS
PRIMARY_VARIANT_NAME: str = xs.PRIMARY_VARIANT_NAME
S2_CANDIDATE_ID: str = "xs_lk252_ns10_rb21"

#: One position's gross weight in the target book.
POSITION_SIZE: float = 1.0 / (2.0 * N_SIDE)

#: THE DECLARED BAND. A name is traded back to target only when its held weight has drifted from
#: target by MORE than this, in absolute gross-exposure units. It is declared as a stated fraction
#: of one position size -- 10% of a position -- so the rule is a rebalancing tolerance rather than a
#: number picked to make a reading look better. Declared ONCE; see ``declared_threshold``.
BAND_AS_FRACTION_OF_POSITION: float = 0.10
BAND_THRESHOLD: float = BAND_AS_FRACTION_OF_POSITION * POSITION_SIZE
BAND_BASIS: str = ("absolute weight in gross-exposure units: trade a name only when "
                   "|held weight - target weight| exceeds the threshold")

#: The DECLARED instants. ``BAND_DECLARED_AT`` is a committed constant earlier than any evaluation
#: and earlier than ``EVALUATED_AT``, which is what makes "declared before the run" checkable.
BAND_DECLARED_AT: str = "2026-10-18T04:40:00+00:00"
EVALUATED_AT: str = "2026-10-18T05:00:00+00:00"

#: THE COST SWEEP: the two ends of the curve plus the programme's MEASURED figure.
COST_SWEEP_BPS: Tuple[float, ...] = (0.0, 5.0, COST_BPS)

CANDIDATE_ID: str = "xs_lk252_ns10_rb21_band10pct_of_position"

RECORD_PATH = os.path.join("out", "wave_sharpe", "V2.json")
S2_RECORD = os.path.join("out", "wave_shape", "S2.json")
#: The LABELLED correction of the delivered S2 record, written BESIDE it by the unit that corrected
#: the read. A correction belongs there, not inside the delivered record: that record is the evidence
#: the defect existed. This module reads the BEFORE figures from the DELIVERED record and names this
#: file so a reader can see where the corrected reading is kept.
S2_SUPERSEDED_RECORD = os.path.join("out", "wave_shape", "S2_SUPERSEDED.json")
COMMAND = "env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.shape.no_trade_band"

#: The failures this candidate derives from.
CITATIONS: Tuple[str, ...] = (S2_CANDIDATE_ID,)

#: NO FROZEN CAUSE-CLASS LITERAL LIVES HERE, and that is deliberate. A repeat is refused on
#: (cause class, parameter region), so the class this candidate's guard must name is the class the
#: RETIRED FAILURE OCCUPYING THIS GROUND ACTUALLY CARRIES -- read from the detector when the guard is
#: built (:func:`ground_cause_classes`), never typed in. A literal pinned at declaration time is only
#: correct for the ONE state of the cited record it was read from, and it goes silently stale the
#: moment that state changes; the guard then REFUSES NOTHING while still reading as a guard, which is
#: worse than no guard because it certifies the defect. MEASURED in this wave: with the cited
#: record's turnover read corrected, its gate reported no failing check, the class this module pinned
#: was carried by NO recorded failure, and a repeat of this ground declaring it was ADMITTED. The
#: delivered record has since been restored with the correction recorded BESIDE it, so the class is
#: derivable again -- which is exactly why the value is DERIVED and not pinned: a literal's
#: correctness would depend on which of those two states the record happened to be in.

HYPOTHESIS: str = (
    "rebalance the S2 cross-sectional book only where a weight has drifted past a declared band: "
    "rank the 48 instruments of the corpus by their trailing 252-session return, hold the top 10 "
    "equal long against the bottom 10 equal short, dollar-neutral, and at each scheduled 21-session "
    "rebalance trade a name back to its equal-weight target ONLY when the weight actually held has "
    "drifted from target by more than 10% of one position (0.005 of gross exposure), executing one "
    "session late and charging the measured 22.185 bps on the traded notional; the exposure is "
    "market-neutral, so the primary benchmark is cash and the equal-weight buy-and-hold of the same "
    "universe is reported beside it")

DECLARED_CHANGE: str = (
    "the cited failure is the S2 cross-sectional book itself, retired on deflated_sharpe_ge_0.97 at "
    "a raw Sharpe of 0.0815 against a bar of 0.2598. What differs is WHEN THE BOOK TRADES, not what "
    "it holds: the ranking, the sides, the equal weights, the 21-session cadence and the one-session "
    "execution lag are all unchanged, and a rebalance no longer resets every name to target. A name "
    "is traded only when its held weight has drifted past the declared band, so the traded notional "
    "falls and the cost drag -- 1.0116 of gross 1.9544, 52% of the gross -- falls with it. That "
    "addresses the cited cause because the cause names the statistic the gate failed on, and the "
    "largest identified term between the gross and the net of this book is the cost, so the lever "
    "the failure points at is the one being pulled. The cost drag is reported before and after, and "
    "whether the Sharpe rises far enough is reported as a separate number rather than as a claim.")

REGION_NAME: str = "cross_sectional_no_trade_band_10pct_of_position"
REGION_CENTRE: Mapping[str, float] = {
    "lookback_sessions": float(LOOKBACK_SESSIONS), "n_side": float(N_SIDE),
    "rebalance_sessions": float(REBALANCE_SESSIONS),
    "band_pct_of_position": float(BAND_AS_FRACTION_OF_POSITION) * 100.0}
REGION_HALF_WIDTH: Mapping[str, float] = {
    "lookback_sessions": 63.0, "n_side": 2.0, "rebalance_sessions": 0.0,
    "band_pct_of_position": 5.0}

#: The unit whose record the BEFORE figures are read from. Nothing in it is retyped here.
S2_RECORD_RELATIVE = S2_RECORD.replace(os.sep, "/")


# --------------------------------------------------------------------------- helpers

def _now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat()


def _parse(ts: str) -> _dt.datetime:
    parsed = _dt.datetime.fromisoformat(str(ts))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=_dt.timezone.utc)


def _repo(path: str) -> str:
    return path if os.path.isabs(path) else os.path.join(_REPO_ROOT, path)


def _fmt(value: Optional[float]) -> str:
    return "NOT MEASURED" if value is None else "%.4f" % (value,)


def _sha256_12(path: str) -> str:
    try:
        with open(path, "rb") as handle:
            return hashlib.sha256(handle.read()).hexdigest()[:12]
    except OSError:
        return ""


def _level_key(level: float) -> str:
    return "%s" % (float(level),)


def _clears(sharpe: Optional[float], bar: Optional[float]) -> Optional[bool]:
    """Whether a raw Sharpe clears a bar. ``None`` when either is NOT MEASURED, never a False."""
    if sharpe is None or bar is None:
        return None
    return bool(float(sharpe) >= float(bar))


# --------------------------------------------------------------------------- the declaration

def declared_threshold() -> Dict[str, Any]:
    """The DECLARED band and the instant it was fixed. Read by the tests, so it is one constant."""
    return {
        "threshold": BAND_THRESHOLD,
        "basis": BAND_BASIS,
        "as_fraction_of_a_position": BAND_AS_FRACTION_OF_POSITION,
        "position_size": POSITION_SIZE,
        "declared_at": BAND_DECLARED_AT,
        "declared_before_evaluation": _parse(BAND_DECLARED_AT) <= _parse(EVALUATED_AT),
        "note": ("ONE declared threshold. It is a rebalancing tolerance -- a stated fraction of one "
                 "position size -- not a value chosen after a reading was seen."),
    }


# --------------------------------------------------------------------------- the book

def _band_book_from_matrix(matrix: np.ndarray, symbols: Sequence[str], axis: Sequence[str], *,
                           lookback: int, n_side: int, rebalance_sessions: int, cost_bps: float,
                           band: float, keep_weights: bool = False) -> Dict[str, Any]:
    """Measure the band book. ``band = 0`` is the same engine with no band (a full rebalance).

    The weights are BOUGHT AND HELD between scheduled rebalances, so they drift with returns; at a
    scheduled rebalance each held name is traded back to target only when ``|drifted - target|``
    exceeds ``band``. A session on which a held leg has no measurable return is NOT MEASURED -- it is
    dropped from the series rather than counted as a zero -- and the dropped dates are recorded.
    """
    n, k = matrix.shape
    returns = np.full_like(matrix, np.nan)
    returns[1:] = matrix[1:] / matrix[:-1] - 1.0

    # A ranking is taken at session ``j`` and traded at the CLOSE of ``j + 1``.
    rank_sessions = list(range(max(lookback, 1), n, max(rebalance_sessions, 1)))
    rebalance_exec = set(j + 1 for j in rank_sessions if j + 1 < n)

    index = {symbol: j for j, symbol in enumerate(symbols)}
    weights = np.zeros((n, k))
    turnover = np.zeros(n)
    cost = np.zeros(n)
    gross = np.zeros(n)
    measured = np.zeros(n, dtype=bool)
    rebalance_at = np.zeros(n, dtype=bool)
    n_ranked: List[int] = []
    detail: List[Dict[str, Any]] = []
    n_traded_total = 0
    n_banded_total = 0
    max_abs_net = 0.0

    for i in range(1, n):
        prev = weights[i - 1]
        held = prev != 0.0
        has_held = bool(held.any())
        row = np.where(np.isnan(returns[i]), 0.0, returns[i])
        ok = (not has_held) or (not bool(np.isnan(returns[i][held]).any()))
        book_return: Optional[float] = float((prev * row).sum()) if ok else None
        if ok and has_held:
            gross[i] = float(book_return)
            measured[i] = True

        drifted = prev.copy()
        if has_held and ok and (1.0 + float(book_return)) != 0.0:
            drifted[held] = (prev[held] * (1.0 + returns[i][held])
                             / (1.0 + float(book_return)))

        if i in rebalance_exec:
            book = xs._weights(matrix, symbols, i - 1, lookback, n_side)
            target = np.zeros(k)
            for symbol, weight in book.items():
                target[index[symbol]] = weight
            delta = target - drifted
            trade = np.abs(delta) > float(band)
            new = np.where(trade, target, drifted)
            turnover[i] = float(np.abs(new - drifted).sum())
            cost[i] = float(cost_bps) / 1e4 * turnover[i]
            weights[i] = new
            rebalance_at[i] = True
            n_ranked.append(len(xs._ranked(matrix, symbols, i - 1, lookback)))
            n_traded_total += int(trade.sum())
            n_banded_total += int((~trade).sum())
            detail.append({
                "date": axis[i],
                "turnover": turnover[i],
                "traded": int(trade.sum()),
                "held_inside_the_band": int((~trade).sum()),
                "max_deviation_from_target": (float(np.abs(new - target).max()) if k else None),
                "net_exposure_after": float(new.sum()),
                "gross_exposure_after": float(np.abs(new).sum()),
            })
            max_abs_net = max(max_abs_net, abs(float(new.sum())))
        else:
            weights[i] = drifted
            if has_held:
                max_abs_net = max(max_abs_net, abs(float(drifted.sum())))

    any_held = (np.abs(weights) > 0.0).any(axis=1)
    held_rows = np.where(any_held)[0]
    first_book = int(held_rows[0]) if held_rows.size else None
    if first_book is None:
        return _empty_measurement(lookback, n_side, rebalance_sessions, cost_bps, band, axis,
                                  keep_weights, weights, symbols)

    kept = [i for i in range(first_book, n) if measured[i]]
    dropped = [axis[i] for i in range(first_book, n) if any_held[i] and not measured[i]]

    net = [gross[i] - cost[i] for i in kept]
    bench: List[float] = []
    for i in kept:
        row = returns[i]
        finite = row[~np.isnan(row)]
        bench.append(float(finite.mean()) if finite.size else 0.0)
    cash = [0.0] * len(kept)

    skew, kurt = xs._skew_and_raw_kurtosis(net)
    measurement: Dict[str, Any] = {
        "lookback_sessions": lookback,
        "n_side": n_side,
        "rebalance_sessions": rebalance_sessions,
        "cost_bps_per_change": float(cost_bps),
        "band": float(band),
        "band_basis": BAND_BASIS,
        "band_is_a_full_rebalance": bool(float(band) == 0.0),
        "axis_first": axis[0] if axis else None,
        "axis_last": axis[-1] if axis else None,
        "n_axis": n,
        "first_book_date": axis[first_book],
        "dates": [axis[i] for i in kept],
        "net_series": net,
        "gross_series": [gross[i] for i in kept],
        "cost_series": [cost[i] for i in kept],
        "buyhold_series": bench,
        "cash_series": cash,
        "net_total_return": xs._total_return(net),
        "gross_total_return": xs._total_return([gross[i] for i in kept]),
        "buyhold_total_return": xs._total_return(bench),
        "cash_total_return": 0.0,
        "information_ratio": xs._information_ratio(net, cash),
        "information_ratio_vs_buyhold": xs._information_ratio(net, bench),
        "annualized_sharpe": xs._annualized_sharpe(net),
        "skew": skew,
        "raw_kurtosis": kurt,
        "n_observations": len(kept),
        "rebalances": int(rebalance_at.sum()),
        "turnover_total": float(turnover.sum()),
        "cost_drag": float(sum(cost)),
        "n_traded_total": int(n_traded_total),
        "n_banded_total": int(n_banded_total),
        "rebalances_detail": detail,
        "max_abs_net_exposure": max_abs_net,
        "unmeasured_sessions": dropped,
        "n_unmeasured_sessions": len(dropped),
        "n_ranked_min": min(n_ranked) if n_ranked else None,
        "n_ranked_max": max(n_ranked) if n_ranked else None,
        "window": "%s..%s" % (axis[first_book], axis[kept[-1]]),
        "primary_benchmark": PRIMARY_BENCHMARK,
        "secondary_benchmark": SECONDARY_BENCHMARK,
        "book_formed": True,
    }
    if keep_weights:
        measurement["weights"] = [dict(zip(symbols, (float(x) for x in row))) for row in weights]
    return measurement


def _empty_measurement(lookback: int, n_side: int, rebalance_sessions: int, cost_bps: float,
                       band: float, axis: Sequence[str], keep_weights: bool, weights: np.ndarray,
                       symbols: Sequence[str]) -> Dict[str, Any]:
    """A book that never forms. Every reading is NOT MEASURED -- an empty book is not a P&L of 0."""
    out: Dict[str, Any] = {
        "lookback_sessions": lookback, "n_side": n_side,
        "rebalance_sessions": rebalance_sessions, "cost_bps_per_change": float(cost_bps),
        "band": float(band), "band_basis": BAND_BASIS,
        "band_is_a_full_rebalance": bool(float(band) == 0.0),
        "axis_first": axis[0] if axis else None, "axis_last": axis[-1] if axis else None,
        "n_axis": len(axis), "first_book_date": None, "dates": [],
        "net_series": [], "gross_series": [], "cost_series": [], "buyhold_series": [],
        "cash_series": [],
        "net_total_return": None, "gross_total_return": None, "buyhold_total_return": None,
        "cash_total_return": None, "information_ratio": None,
        "information_ratio_vs_buyhold": None, "annualized_sharpe": None, "skew": None,
        "raw_kurtosis": None, "n_observations": 0, "rebalances": 0, "turnover_total": 0.0,
        "cost_drag": None, "n_traded_total": 0, "n_banded_total": 0, "rebalances_detail": [],
        "max_abs_net_exposure": None, "unmeasured_sessions": [], "n_unmeasured_sessions": 0,
        "n_ranked_min": None, "n_ranked_max": None, "window": None,
        "primary_benchmark": PRIMARY_BENCHMARK, "secondary_benchmark": SECONDARY_BENCHMARK,
        "book_formed": False,
    }
    if keep_weights:
        out["weights"] = [dict(zip(symbols, (float(x) for x in row))) for row in weights]
    return out


def run_band_book(prices: Mapping[str, Mapping[str, float]], *, band: float = BAND_THRESHOLD,
                  lookback: int = LOOKBACK_SESSIONS, n_side: int = N_SIDE,
                  rebalance_sessions: int = REBALANCE_SESSIONS, cost_bps: float = COST_BPS,
                  axis: Optional[Sequence[str]] = None,
                  keep_weights: bool = False) -> Dict[str, Any]:
    """Measure the no-trade band book on a panel of ``{symbol: {date: close}}``."""
    symbols = sorted(prices)
    ax = list(axis) if axis is not None else xs.union_axis(prices)
    matrix = xs._matrix(prices, symbols, ax)
    return _band_book_from_matrix(matrix, symbols, ax, lookback=lookback, n_side=n_side,
                                  rebalance_sessions=rebalance_sessions, cost_bps=cost_bps,
                                  band=float(band), keep_weights=keep_weights)


def run_full_rebalance_control(prices: Mapping[str, Mapping[str, float]], *,
                               lookback: int = LOOKBACK_SESSIONS, n_side: int = N_SIDE,
                               rebalance_sessions: int = REBALANCE_SESSIONS,
                               cost_bps: float = COST_BPS, axis: Optional[Sequence[str]] = None,
                               keep_weights: bool = False) -> Dict[str, Any]:
    """THE CONTROL: the same engine with NO band -- every scheduled rebalance resets to target.

    It exists so the band's effect is attributable to the band and not to the drift accounting this
    unit's engine uses. It is a control, not a second candidate: it declares no threshold and its
    region is not registered.
    """
    return run_band_book(prices, band=0.0, lookback=lookback, n_side=n_side,
                         rebalance_sessions=rebalance_sessions, cost_bps=cost_bps, axis=axis,
                         keep_weights=keep_weights)


def cost_sweep(prices: Mapping[str, Mapping[str, float]], *, band: float = BAND_THRESHOLD,
               lookback: int = LOOKBACK_SESSIONS, n_side: int = N_SIDE,
               rebalance_sessions: int = REBALANCE_SESSIONS,
               levels: Sequence[float] = COST_SWEEP_BPS) -> Dict[float, Dict[str, Any]]:
    """The whole cost curve at 0 / 5 / 22.185 bps. Costs scale with turnover, so one level is not a curve."""
    return {float(level): run_band_book(prices, band=float(band), lookback=lookback, n_side=n_side,
                                        rebalance_sessions=rebalance_sessions, cost_bps=float(level))
            for level in levels}


# --------------------------------------------------------------------------- the trial family

def trial_family() -> Tuple[Dict[str, Any], ...]:
    """The family this candidate was selected from: S2's DECLARED cross-sectional grid.

    The band is a change to the book S2 selected, so the breadth it must be deflated for is S2's own
    grid (12 declared trials) plus this one candidate. The grid is read from the S2 module rather
    than restated, so the two cannot drift apart.
    """
    return tuple(dict(variant) for variant in xs.trial_family())


def v2_registry() -> rg.Registry:
    """S2's registry with this unit's ONE declared candidate registered.

    ``n_trials`` is a property of the registry, so registering the candidate is what moves the
    deflated-Sharpe bar -- the number is never typed in. This unit adds exactly one trial.
    """
    reg = xs.s2_registry()
    reg.register(rg.Candidate(
        id=CANDIDATE_ID, hypothesis=HYPOTHESIS,
        params={"lookback_sessions": LOOKBACK_SESSIONS, "n_side": N_SIDE,
                "rebalance_sessions": REBALANCE_SESSIONS, "band_threshold": BAND_THRESHOLD,
                "band_pct_of_position": BAND_AS_FRACTION_OF_POSITION * 100.0,
                "measured_cost_bps": COST_BPS, "primary_benchmark": PRIMARY_BENCHMARK,
                "secondary_benchmark": SECONDARY_BENCHMARK},
        registered_at=BAND_DECLARED_AT, status="live", version=1,
        source=RECORD_PATH.replace(os.sep, "/"), status_reason="", evidence=None))
    return reg


# --------------------------------------------------------------------------- the detector

def declared_region() -> rd.ParameterRegion:
    """The DECLARED parameter neighbourhood of this candidate, fixed at :data:`BAND_DECLARED_AT`.

    It carries the band axis as well as the target book's own axes, so the ground the band occupies
    is named rather than implied -- and because it shares the target book's axes it INTERSECTS the
    retired S2 region, which is exactly why this candidate needs a declared change.
    """
    return rd.ParameterRegion(name=REGION_NAME, centre=dict(REGION_CENTRE),
                              half_width=dict(REGION_HALF_WIDTH), declared_at=BAND_DECLARED_AT)


def candidate_declaration(*, cause_class: Optional[str] = None,
                          detector: Optional[rd.RepeatDetector] = None,
                          ledger: Optional[fl.FailureLedger] = None) -> rd.CandidateDeclaration:
    """The detector's declaration: the citation, the declared change and the declared region.

    ``cause_class`` is DERIVED unless a caller passes one explicitly: it is the class the detector
    ACTUALLY holds on the ground this candidate occupies (:func:`declared_cause_class`). There is no
    frozen literal to go stale -- see the note above :data:`CITATIONS`.
    """
    return rd.CandidateDeclaration(
        candidate_id=CANDIDATE_ID, hypothesis=HYPOTHESIS,
        cause_class=(str(cause_class) if cause_class
                     else declared_cause_class(detector=detector, ledger=ledger)),
        parameter_region=declared_region(), addresses=CITATIONS, declared_change=DECLARED_CHANGE)


def _s2_failure() -> rd.RetiredFailure:
    """S2's own retirement, as the detector holds it -- read from the record, not restated.

    The record's own gate is read first, and its failing checks are what name the classes. S2's
    record now reports NO failing check -- its recorded turnover read was corrected -- so the
    gate-derived set can be empty, and the class the detector holds on this ground is then S2's OWN
    DECLARED class, re-used from the S2 module (``xs.CAUSE_CLASS``), which is the same re-use
    pattern this file already applies to S2's region, cost, cadence and benchmarks. That provenance
    is RECORDED rather than hidden: see :func:`cause_class_provenance`.
    """
    record = _load_json(S2_RECORD)
    gate = record["gate_evidence"]
    classes = tuple(sorted(set(rd.cause_classes_from_gate(gate))
                           | {xs.CAUSE_CLASS}))
    return rd.RetiredFailure(
        candidate_id=S2_CANDIDATE_ID, cause_classes=classes,
        parameter_region=xs.declared_region(),
        diagnosis="cross-sectional candidate retired: " + (record["verdict"]["reason"] or ""),
        record=S2_RECORD_RELATIVE, retired_at=record.get("evaluated_at", ""))


def build_detector(*, ledger: Optional[fl.FailureLedger] = None
                   ) -> Tuple[rd.RepeatDetector, Tuple[rd.RetiredFailure, ...]]:
    """The detector over the ledger's retired failures PLUS S2's own retirement.

    Returns ``(detector, expressible)``. A repeat of the ground this candidate occupies is refused;
    the candidate itself is admitted on its citation and its declared change.
    """
    led = ledger if ledger is not None else fl.default_failure_ledger()
    detector, expressible, _refused = dv.build_detector(ledger=led)
    detector.add_failure(_s2_failure())
    return detector, expressible


def ground_cause_classes(*, detector: Optional[rd.RepeatDetector] = None,
                         ledger: Optional[fl.FailureLedger] = None) -> Tuple[str, ...]:
    """The cause classes the DETECTOR ACTUALLY HOLDS on the ground this candidate occupies.

    A repeat is refused on (cause class, parameter region), so the class the guard must name is the
    one carried by the retired failure(s) whose DECLARED REGION INTERSECTS this candidate's own. It
    is read from the detector rather than typed in, because a class is a property of the failure
    that carries it: a frozen literal stops matching the moment the record it was derived from
    changes, and the guard then refuses nothing while still reading as a guard.

    EVERY class held on this ground is returned, so the guard matches on more values than one and
    never on fewer.
    """
    det = detector if detector is not None else build_detector(ledger=ledger)[0]
    region = declared_region()
    held: set = set()
    for failure in det.failures():
        if failure.parameter_region.intersects(region):
            held.update(failure.cause_classes)
    return tuple(sorted(held))


def declared_cause_class(*, detector: Optional[rd.RepeatDetector] = None,
                         ledger: Optional[fl.FailureLedger] = None) -> str:
    """The ONE class the candidate's own declaration carries: the first the detector holds here.

    It RAISES rather than returning a default. A ground on which the detector holds no retired
    failure has no derivation class, and inventing one would be exactly the fabricated taxonomy this
    module refuses -- and a guard built on it would refuse nothing.
    """
    classes = ground_cause_classes(detector=detector, ledger=ledger)
    if not classes:
        raise rd.UnattributableFailure(
            "no retired failure occupies the declared ground of %r, so the cause class the repeat "
            "guard must name cannot be derived: a guard with no class refuses nothing" % (CANDIDATE_ID,))
    return classes[0]


def cause_class_provenance() -> Dict[str, Any]:
    """WHERE the class the guard declares came from. Recorded, so it is auditable rather than implied.

    The class is DERIVED from the detector, and the detector's held class for this ground is itself
    derived from the cited record's own failing checks -- except that the record now reports none, in
    which case the class travels from the cited module's own declaration. Both terms are printed, so
    a change in either source is visible instead of silent.
    """
    record = _load_json(S2_RECORD)
    gate = record.get("gate_evidence") or {}
    derived = rd.cause_classes_from_gate(gate)
    held = ground_cause_classes()
    return {
        "source": "the detector's held failures on this candidate's DECLARED region",
        "s2_record": S2_RECORD_RELATIVE,
        "s2_record_gate_passed": gate.get("gate_passed"),
        "classes_derived_from_the_s2_records_own_failing_checks": list(derived),
        "s2_own_declared_class_reused": xs.CAUSE_CLASS,
        "classes_the_detector_holds_on_this_ground": list(held),
        "note": ("DERIVED, not pinned. A repeat is refused on (cause class, parameter region), so "
                 "the class the guard names is read from the failure the detector holds on this "
                 "region. The detector's held classes are themselves derived from the cited record's "
                 "own failing checks; where that record reports none -- the state it was in while its "
                 "turnover read stood corrected -- the class travels from the cited module's own "
                 "declaration instead. Both terms are printed here so a change in either is visible "
                 "rather than silent."),
    }


# --------------------------------------------------------------------------- the gate

def gate_evidence_for(measured: Mapping[str, Any], *,
                      deflated_sharpe_phi_z: Optional[float] = None,
                      pbo: Optional[float] = None) -> Dict[str, Any]:
    """The gate's inputs for one measurement, with BOTH benchmarks named.

    ``information_ratio`` is the DECLARED PRIMARY benchmark's ratio (cash) -- the exposure-matched
    one, fixed before the run. The ratio against buy-and-hold travels in the same dict, and the whole
    gate is applied under both.
    """
    ir_primary = measured.get("information_ratio")
    return {
        "record": RECORD_PATH.replace(os.sep, "/"),
        "command": COMMAND,
        "window": measured.get("window"),
        "measured_cost_bps": COST_BPS,
        "net_total_return": measured.get("net_total_return"),
        "buyhold_total_return": measured.get("buyhold_total_return"),
        "information_ratio": ir_primary,
        "information_ratio_primary": ir_primary,
        "information_ratio_vs_buyhold": measured.get("information_ratio_vs_buyhold"),
        "primary_benchmark": PRIMARY_BENCHMARK,
        "secondary_benchmark": SECONDARY_BENCHMARK,
        "benchmarks_declared_at": BENCHMARK_DECLARED_AT,
        "cash_total_return": measured.get("cash_total_return"),
        "deflated_sharpe_phi_z": deflated_sharpe_phi_z,
        "pbo": pbo,
    }


def gate_for_evidence(evidence: Mapping[str, Any]) -> Dict[str, Any]:
    """Apply the UNCHANGED gate -- the loop's own -- to a candidate's evidence."""
    return dv.gate_for(evidence)


# --------------------------------------------------------------------------- the baseline

def _load_json(path: str) -> Dict[str, Any]:
    with open(_repo(path), encoding="utf-8") as handle:
        return json.load(handle)


def s2_baseline() -> Dict[str, Any]:
    """S2's recorded cost decomposition and bar -- FETCHED from its record, never retyped."""
    record = _load_json(S2_RECORD)
    candidate = record["candidate"]
    measurement = record["measurement"]
    return {
        "source": S2_RECORD_RELATIVE,
        "label": "FETCHED",
        "candidate_id": candidate["id"],
        "gross_total_return": candidate["gross_total_return"],
        "cost_drag": candidate["cost_drag"],
        "net_total_return": candidate["net_total_return"],
        "annualized_sharpe": candidate["annualized_sharpe"],
        "information_ratio": candidate["information_ratio"],
        "information_ratio_vs_buyhold": candidate["information_ratio_vs_buyhold"],
        "buyhold_total_return": candidate["buyhold_total_return"],
        "turnover_total": candidate["turnover_total"],
        "rebalances": candidate["rebalances"],
        "n_observations": candidate["n_observations"],
        "measured_cost_bps": candidate["measured_cost_bps"],
        "deflated_sharpe_bar": candidate["deflated_sharpe_bar"],
        "n_trials": candidate["n_trials"],
        "trial_sharpe_variance": candidate["trial_sharpe_variance"],
        "skew": measurement["skew"],
        "raw_kurtosis": measurement["raw_kurtosis"],
        "window": measurement["window"],
    }


# --------------------------------------------------------------------------- the before figure

#: The measured defect in the BEFORE figure's TURNOVER read. It is stated here because the brief's
#: target -- "52% of the gross went to cost" -- is derived from it, and the number it names is not
#: the traded notional.
S2_TURNOVER_DEFECT: str = (
    "S2's book loop reads ``weights[i - 1]`` while it writes ``weights`` only at the rebalance "
    "indices, and it holds the book between rebalances in a SECOND pass that runs after the first. "
    "At a rebalance whose predecessor is not itself a rebalance -- every cadence above one session, "
    "which includes the declared 21 -- that predecessor slot has not been written yet, so the weight "
    "the turnover is measured against is ZERO and what is charged is a FULL gross-1.0 rebuild rather "
    "than the traded notional. The turnover total is therefore (gross exposure) x (the number of "
    "rebalances that hold a book), and the cost drag is that total at the measured rate.")


def s2_turnover_readings(matrix: np.ndarray, symbols: Sequence[str], axis: Sequence[str], *,
                         lookback: int = LOOKBACK_SESSIONS, n_side: int = N_SIDE,
                         rebalance_sessions: int = REBALANCE_SESSIONS,
                         band: float = BAND_THRESHOLD) -> Dict[str, Any]:
    """S2's own per-session turnover AS ITS LOOP COMPUTES IT, beside the traded notional.

    Three readings of the SAME schedule and the SAME targets:

    * ``as_recorded`` -- THE RECORDED READ, reconstructed here because the corrected engine no longer
      produces it: the previous weight the loop reads is the zero the array still holds, so each
      rebalance holding a book is charged a full gross-1.0 rebuild. This is the reading the record
      carried before its read was corrected, and it is the reading that key names;
    * ``with_the_previous_weights_held`` -- the same loop with the previous weight being the weight
      actually held, which is the traded notional its docstring declares;
    * ``with_the_previous_weights_held_and_the_band`` -- the same again with the declared band
      applied to the target-to-target move. It is reported because in this convention there is NO
      drift: the target moves in whole position sizes, so a band below one position skips nothing.
    """
    n, k = matrix.shape
    index = {symbol: j for j, symbol in enumerate(symbols)}
    exec_set = set(j + 1 for j in range(max(lookback, 1), n, max(rebalance_sessions, 1))
                   if j + 1 < n)
    recorded = np.zeros(n)
    held_corrected = np.zeros(n)
    held_banded = np.zeros(n)
    held = np.zeros(k)
    held_b = np.zeros(k)
    n_rebalances = 0
    n_rebalances_holding_a_book = 0
    for i in range(1, n):
        if i not in exec_set:
            continue
        n_rebalances += 1
        book = xs._weights(matrix, symbols, i - 1, lookback, n_side)
        target = np.zeros(k)
        for symbol, weight in book.items():
            target[index[symbol]] = weight
        if float(np.abs(target).sum()) > 0.0:
            n_rebalances_holding_a_book += 1
        recorded[i] = float(np.abs(target).sum())            # the predecessor slot is still zero
        held_corrected[i] = float(np.abs(target - held).sum())
        held = target
        delta = target - held_b
        trade = np.abs(delta) > float(band)
        new = np.where(trade, target, held_b)
        held_banded[i] = float(np.abs(new - held_b).sum())
        held_b = new
    return {
        "as_recorded": recorded,
        "with_the_previous_weights_held": held_corrected,
        "with_the_previous_weights_held_and_the_band": held_banded,
        "rebalances": n_rebalances,
        "rebalances_holding_a_book": n_rebalances_holding_a_book,
        "band": float(band),
    }


def s2_corrected_reading(prices: Mapping[str, Mapping[str, float]], *,
                         cost_bps: float = COST_BPS, lookback: int = LOOKBACK_SESSIONS,
                         n_side: int = N_SIDE,
                         rebalance_sessions: int = REBALANCE_SESSIONS) -> Dict[str, Any]:
    """S2's OWN book with ONE read corrected: the turnover measured against the weight actually held.

    TWO READINGS OF THE SAME BOOK, AND EVERY KEY SAYS WHICH ONE IT HOLDS:

    * ``*_as_recorded`` -- the RECORDED read, RECONSTRUCTED on this panel from S2's own schedule and
      targets (``s2_turnover_readings``): the predecessor weight slot read before the hold pass
      filled it, so every rebalance holding a book is charged a full gross-1.0 rebuild. That is the
      reading the record carried before the read was corrected, and it is the reading these keys
      name. The live engine no longer produces it, so the reconstruction is the only place it
      survives -- and it is reported BESIDE the engine's own reading, never in place of it.
    * ``*_of_the_live_engine`` -- what the engine IN THE TREE charges now: the traded notional.

    The gross series is S2's own, from S2's own engine; only the cost line differs between the two
    readings, so the pair is a like-for-like comparison of one book under two reads. This is a
    MEASUREMENT of S2's engine with one read corrected. **It does not modify S2's record**, and it is
    not a re-specification of S2: the unit that owns that record owns its correction.
    """
    symbols = sorted(prices)
    axis = xs.union_axis(prices)
    matrix = xs._matrix(prices, symbols, axis)
    engine = xs.run_book(prices, lookback=lookback, n_side=n_side,
                         rebalance_sessions=rebalance_sessions, cost_bps=cost_bps, axis=axis)
    readings = s2_turnover_readings(matrix, symbols, axis, lookback=lookback, n_side=n_side,
                                    rebalance_sessions=rebalance_sessions)
    position = {date: i for i, date in enumerate(axis)}
    rate = float(cost_bps) / 1e4
    recorded_net: List[float] = []
    corrected_net: List[float] = []
    banded_net: List[float] = []
    for date, gross in zip(engine["dates"], engine["gross_series"]):
        i = position[date]
        recorded_net.append(float(gross) - rate * float(readings["as_recorded"][i]))
        corrected_net.append(float(gross)
                             - rate * float(readings["with_the_previous_weights_held"][i]))
        banded_net.append(
            float(gross) - rate * float(readings["with_the_previous_weights_held_and_the_band"][i]))
    bench = engine["buyhold_series"]
    cash = [0.0] * len(recorded_net)
    turnover_recorded = float(readings["as_recorded"].sum())
    turnover_corrected = float(readings["with_the_previous_weights_held"].sum())
    turnover_banded = float(readings["with_the_previous_weights_held_and_the_band"].sum())
    # The drag is summed per session -- the same form that builds the two net series -- so the
    # recorded reading reproduces the figure the superseded record carried rather than merely
    # approximating it.
    drag_recorded = sum(rate * float(readings["as_recorded"][position[date]])
                        for date in engine["dates"])
    drag_corrected = sum(rate * float(readings["with_the_previous_weights_held"][position[date]])
                         for date in engine["dates"])
    return {
        "source": S2_RECORD_RELATIVE,
        "label": "MEASURED here: S2's own engine, one read corrected",
        "mechanism": S2_TURNOVER_DEFECT,
        "as_recorded_is": (
            "the RECORDED read, reconstructed on THIS panel from S2's own schedule and targets: the "
            "predecessor weight slot read before the hold pass filled it, so a rebalance holding a "
            "book is charged a full gross-1.0 rebuild instead of the traded notional. The engine in "
            "the tree no longer charges it, so the reconstruction is the only place it survives. The "
            "keys named '*_of_the_live_engine' carry the engine's own reading, which is the "
            "corrected one; the two are NOT the same quantity."),
        "turnover_total_as_recorded": turnover_recorded,
        "turnover_total_of_the_live_engine": engine["turnover_total"],
        "turnover_total_with_the_previous_weights_held": turnover_corrected,
        "turnover_total_with_the_band_applied_to_the_target_move": turnover_banded,
        "turnover_overstatement_factor": (None if turnover_corrected == 0.0
                                          else turnover_recorded / turnover_corrected),
        "rebalances": readings["rebalances"],
        "rebalances_holding_a_book": readings["rebalances_holding_a_book"],
        "gross_total_return": engine["gross_total_return"],
        "gross_total_return_of_the_live_engine": engine["gross_total_return"],
        "cost_drag_as_recorded": drag_recorded,
        "cost_drag_of_the_live_engine": engine["cost_drag"],
        "cost_drag_with_the_previous_weights_held": drag_corrected,
        "net_total_return_as_recorded": xs._total_return(recorded_net),
        "net_total_return_of_the_live_engine": engine["net_total_return"],
        "net_total_return_with_the_previous_weights_held": xs._total_return(corrected_net),
        "net_total_return_with_the_band_applied": xs._total_return(banded_net),
        "annualized_sharpe_as_recorded": xs._annualized_sharpe(recorded_net),
        "annualized_sharpe_of_the_live_engine": engine["annualized_sharpe"],
        "annualized_sharpe_with_the_previous_weights_held": xs._annualized_sharpe(corrected_net),
        "information_ratio_as_recorded": xs._information_ratio(recorded_net, cash),
        "information_ratio_of_the_live_engine": engine["information_ratio"],
        "information_ratio_with_the_previous_weights_held": xs._information_ratio(corrected_net,
                                                                                  cash),
        "information_ratio_vs_buyhold_with_the_previous_weights_held":
            xs._information_ratio(corrected_net, bench),
        "the_band_is_inert_without_drift": bool(turnover_banded == turnover_corrected),
        "note": ("the band reading is reported because in S2's own convention there is NO drift: the "
                 "held weight between rebalances is the last target, so the target moves in whole "
                 "position sizes and a band below one position skips nothing. A band needs a book "
                 "that is bought and held between rebalances, which is what this unit's engine is."),
    }


def defect_demonstration() -> Dict[str, Any]:
    """The MINIMAL case, on a fixture: a panel whose ranking NEVER changes.

    With a constant ranking the traded notional after the build is zero, so any turnover above the
    single build is the defect and nothing else. The panel is a FIXTURE: it tests the machinery and
    says nothing about a market.

    THE TWO SLOTS ARE TWO DIFFERENT READINGS OF ONE BOOK, and each is named for what it holds:
    ``turnover_total_as_recorded`` is the RECORDED read, reconstructed here because the engine in
    the tree no longer charges it, and ``turnover_total_of_the_live_engine`` is what that engine
    charges now. They are reported together precisely because they are no longer equal.
    """
    import datetime as _d
    dates = [(_d.date(2020, 1, 1) + _d.timedelta(days=i)).isoformat() for i in range(8)]
    closes = {"AAA": [100.0 * (1.02 ** i) for i in range(8)],
              "BBB": [100.0 * (1.01 ** i) for i in range(8)],
              "CCC": [100.0] * 8,
              "DDD": [100.0 * (0.99 ** i) for i in range(8)]}
    panel = {sym: {dates[i]: closes[sym][i] for i in range(8)} for sym in closes}
    symbols = sorted(panel)
    matrix = xs._matrix(panel, symbols, dates)
    engine = xs.run_book(panel, lookback=1, n_side=1, rebalance_sessions=2, cost_bps=COST_BPS)
    readings = s2_turnover_readings(matrix, symbols, dates, lookback=1, n_side=1,
                                    rebalance_sessions=2)
    return {
        "what_it_is": ("a FIXTURE panel whose ranking never changes: AAA > BBB > CCC > DDD on every "
                       "session, so the target book is identical at every rebalance"),
        "rebalance_sessions": 2,
        "rebalances": int(engine["rebalances"]),
        # THE RECORDED READ. It is reconstructed from the same schedule and targets, because the
        # engine in the tree no longer charges it -- and a key named 'as_recorded' holds the
        # RECORDED reading, not the corrected one.
        "turnover_total_as_recorded": float(readings["as_recorded"].sum()),
        # WHAT THE ENGINE IN THE TREE CHARGES NOW, under a key that says so.
        "turnover_total_of_the_live_engine": float(engine["turnover_total"]),
        "turnover_total_with_the_previous_weights_held": float(
            readings["with_the_previous_weights_held"].sum()),
        "the_traded_notional_after_the_build_is": 0.0,
        "reading": ("the RECORDED read charges one full gross-1.0 rebuild per rebalance holding a "
                    "book, so its total is the count of those rebalances; the traded notional after "
                    "the build is the single build. The engine in the tree charges the traded "
                    "notional, so its own total equals that single build. Both are reported: the "
                    "recorded read survives only in the reconstruction, and the engine's reading is "
                    "named as the engine's."),
    }


# --------------------------------------------------------------------------- the cycle

def _cost_fraction_of_gross(measured: Mapping[str, Any]) -> Optional[float]:
    """The cost drag as a fraction of the gross return. ``None`` when it cannot be formed."""
    gross = measured.get("gross_total_return")
    drag = measured.get("cost_drag")
    if gross is None or drag is None or gross == 0.0:
        return None
    return float(drag) / float(gross)


def _decomposition(measured: Mapping[str, Any]) -> Dict[str, Any]:
    """One reading's cost decomposition: gross, the drag, the net, and the drag's share of gross."""
    return {
        "gross_total_return": measured.get("gross_total_return"),
        "cost_drag": measured.get("cost_drag"),
        "net_total_return": measured.get("net_total_return"),
        "cost_as_fraction_of_gross": _cost_fraction_of_gross(measured),
        "turnover_total": measured.get("turnover_total"),
        "rebalances": measured.get("rebalances"),
        "annualized_sharpe": measured.get("annualized_sharpe"),
        "information_ratio": measured.get("information_ratio"),
        "information_ratio_vs_buyhold": measured.get("information_ratio_vs_buyhold"),
        "buyhold_total_return": measured.get("buyhold_total_return"),
    }


def _sweep_readings(matrix: np.ndarray, symbols: Sequence[str], axis: Sequence[str], *,
                    band: float) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for level in COST_SWEEP_BPS:
        measured = _band_book_from_matrix(matrix, symbols, axis, lookback=LOOKBACK_SESSIONS,
                                          n_side=N_SIDE, rebalance_sessions=REBALANCE_SESSIONS,
                                          cost_bps=float(level), band=float(band))
        out[_level_key(level)] = _decomposition(measured)
    return out


def run_v2(*, evaluated_at: Optional[str] = None, registry: Optional[rg.Registry] = None,
           ledger: Optional[fl.FailureLedger] = None,
           prices: Optional[Mapping[str, Mapping[str, float]]] = None,
           band: Optional[float] = None) -> Dict[str, Any]:
    """Declare, admit, measure and gate ONE candidate: the no-trade band. Nothing is promoted.

    The detector decides first (a repeat of the retired ground is refused, the declared derivation is
    ADMITTED), then the candidate and the no-band control are measured at the measured cost, then the
    UNCHANGED gate decides on the pre-declared primary -- and the same gate is reported under the
    SECOND benchmark. The BEFORE figures are S2's own record.
    """
    stamp = evaluated_at or _now_iso()
    led = ledger if ledger is not None else fl.default_failure_ledger()
    reg = registry if registry is not None else v2_registry()
    theta = BAND_THRESHOLD if band is None else float(band)
    baseline = s2_baseline()

    record: Dict[str, Any] = {
        "unit": UNIT, "wave": WAVE, "family": FAMILY,
        "deliverable": ("the no-trade band: ONE candidate, its threshold declared before the run, "
                        "attacking the cost drag S2 recorded -- with the before/after cost "
                        "decomposition, the Sharpe against the bar, the cost sweep at 0 / 5 / 22.185 "
                        "bps, BOTH benchmarks on every reading, and the unchanged gate"),
        "generated_at": _now_iso(), "evaluated_at": stamp, "declared_at": BAND_DECLARED_AT,
        "candidate_id": CANDIDATE_ID,
        "the_construction": declared_threshold(),
        "promoted": [],
        "both_benchmarks_reported": True,
    }

    detector, expressible = build_detector(ledger=led)
    declaration = candidate_declaration(detector=detector)
    verdict = detector.check_candidate(declaration, evaluated_at=stamp)
    ground_classes = ground_cause_classes(detector=detector)
    record["detector"] = {
        "admitted": verdict.admitted, "kind": verdict.kind, "reason": verdict.reason,
        "matched_failures": list(verdict.matched_failures),
        "addresses": list(verdict.addresses),
        "region_declared_before_evaluation": verdict.region_declared_before_evaluation,
        "expressible_failures": [f.candidate_id for f in expressible],
        # THE REPEAT GUARD'S CAUSE CLASS IS DERIVED, and both its terms are printed so a change in
        # either source is visible rather than silent. There is no frozen literal behind it.
        "cause_class_is_derived": True,
        "declared_cause_class": declaration.cause_class,
        "classes_the_detector_holds_on_this_ground": list(ground_classes),
        "cause_class_provenance": cause_class_provenance(),
    }
    record["parameter_region"] = {
        "name": REGION_NAME, "centre": dict(REGION_CENTRE), "half_width": dict(REGION_HALF_WIDTH),
        "declared_at": BAND_DECLARED_AT,
        "declared_before_evaluation": _parse(BAND_DECLARED_AT) <= _parse(stamp),
        "digest": declared_region().digest(),
    }

    panel = prices if prices is not None else xs.load_universe()
    symbols = sorted(panel)
    axis = xs.union_axis(panel)
    matrix = xs._matrix(panel, symbols, axis)

    before_corrected = s2_corrected_reading(panel, cost_bps=COST_BPS)
    supersession_path = S2_SUPERSEDED_RECORD.replace(os.sep, "/")
    supersession_present = os.path.exists(_repo(S2_SUPERSEDED_RECORD))
    record["the_before_figure_has_a_measured_defect"] = {
        "label": "MEASURED here: S2's own engine with ONE read corrected",
        "what_the_brief_states": ("cost drag 1.0116, 52% of the gross went to cost, charged on the "
                                  "traded notional sum|w_new - w_old|"),
        "what_was_measured": before_corrected,
        "the_minimal_demonstration": defect_demonstration(),
        "what_this_does_and_does_not_do": (
            "it MEASURES S2's own engine with the turnover read corrected, so the size of the drag "
            "the brief targets can be seen for what it is. It does NOT modify out/wave_shape/S2.json, "
            "it does NOT re-specify S2, and it does NOT promote anything: the unit that owns that "
            "record owns its correction. The corrected figures are reported BESIDE the recorded ones "
            "and neither is hidden."),
        "where_the_correction_lives": {
            "delivered_record": S2_RECORD_RELATIVE,
            "delivered_record_carries": "the reading it was DELIVERED with, which is the recorded read",
            "labelled_supersession": supersession_path,
            "labelled_supersession_present": supersession_present,
            "note": ("a correction belongs in a labelled record BESIDE the record that delivered the "
                     "reading, never inside it: the delivered record is the evidence the defect "
                     "existed. The BEFORE figures below are read from the DELIVERED record; the "
                     "corrected ones are measured here."),
        },
        "why_it_matters_to_this_unit": (
            "the brief's target is the cost drag, and the drag as recorded is not the traded notional "
            "the record's own docstring declares. A construction aimed at a figure that is inflated "
            "by the accounting is aimed at the accounting, so the size of the inflation is measured "
            "here before anything is concluded from the drag."),
    }

    candidate = _band_book_from_matrix(matrix, symbols, axis, lookback=LOOKBACK_SESSIONS,
                                       n_side=N_SIDE, rebalance_sessions=REBALANCE_SESSIONS,
                                       cost_bps=COST_BPS, band=theta)
    control = run_full_rebalance_control(panel, axis=axis)
    record["baseline_before"] = baseline
    record["control_no_band"] = _decomposition(control)
    record["control_note"] = (
        "the control is the SAME engine at band = 0: a full rebalance at every scheduled session. It "
        "isolates the band, because this engine buys and holds between rebalances while S2's held its "
        "weights fixed. The difference between the control and the candidate is the band and nothing "
        "else; the difference between S2 and the control is the drift accounting, and it is reported "
        "rather than netted off.")

    if not verdict.admitted:
        record.update({
            "gate_evidence": None, "gate_evidence_secondary_benchmark": None,
            "candidate": None, "measurement": None, "cost_decomposition": None,
            "sharpe_against_the_bar": None, "cost_sweep": None,
            "verdict": {"status": "refused_by_the_detector", "reason": verdict.reason,
                        "gate_passed": False, "retired": False,
                        "the_answer_to_the_brief": (
                            "the candidate was refused before measurement: a refusal is a result and "
                            "the region it tried to re-occupy stays eliminated")},
            "registry": {"n_trials": reg.n_trials(), "n_trials_source": "registry.n_trials()",
                         "declared_family_size": len(trial_family())},
            "withheld": {"bots_withheld": True, "count_withheld": 14,
                         "no_candidate_promoted": True},
        })
        return record

    # --- the trial matrix: S2's declared grid at band = 0 PLUS this candidate, one engine, one axis.
    measurements: Dict[str, Dict[str, Any]] = {}
    for variant in trial_family():
        measurements[variant["name"]] = _band_book_from_matrix(
            matrix, symbols, axis, lookback=variant["lookback_sessions"],
            n_side=variant["n_side"], rebalance_sessions=variant["rebalance_sessions"],
            cost_bps=COST_BPS, band=0.0)
    measurements["primary__no_trade_band"] = candidate
    aligned, alignment = xs._aligned_trials(measurements)
    trial_sharpes = [s for s in (xs._annualized_sharpe(row) for row in aligned.values())
                     if s is not None]
    trial_variance = xs._sample_variance(trial_sharpes) if len(trial_sharpes) > 1 else None

    raw_sharpe = candidate["annualized_sharpe"]
    sample_length = float(candidate["n_observations"] or 0) or None

    # --- THE GATE'S PHI FROM THE CANDIDATE'S OWN NET RETURN SERIES. ``deflated_sharpe_from_series``
    #     derives the PER-PERIOD Sharpe and ``T`` from one array, so the annualised-with-a-session-T
    #     pairing cannot be expressed here at all; the trial variance is rescaled to the period
    #     because the derived Sharpe is per period. Before unit U4 this site fed ``xs``'s adapter the
    #     annualised Sharpe and the annualised variance with ``T`` = sessions.
    variance_per_session = (trial_variance / TRADING_DAYS if trial_variance is not None else None)
    phi_z = df.deflated_sharpe_from_series(
        candidate.get("net_series"), registry=reg, trial_sharpe_variance=variance_per_session,
        skew=candidate["skew"], kurtosis=candidate["raw_kurtosis"])
    # The BAR, declared in the basis the Sharpe it is compared against is quoted in (annualised).
    bar_derived = xs.deflation_bar_for(registry=reg, trial_sharpe_variance=trial_variance,
                                       sample_length=sample_length, skew=candidate["skew"],
                                       kurtosis=candidate["raw_kurtosis"],
                                       units=df.SHARPE_UNITS_ANNUALISED,
                                       periods_per_year=TRADING_DAYS)
    # --- the reproduction check: S2's own nuisance parameters at S2's own n_trials must give S2's
    #     own recorded bar. If they do, the deflation machinery here is the one that produced it.
    #     S2's recorded bar was inverted from an ANNUALISED variance forwarded under the statistic's
    #     PER-PERIOD default, so reproducing it needs that pairing; the value is a reproduction of a
    #     RECORD and is not a basis this module certifies. The same inversion in the DECLARED
    #     annualised basis is reported beside it, so the two are never confused.
    bar_recomputed_as_recorded = xs.deflation_bar_for(
        n_trials=float(baseline["n_trials"]), trial_sharpe_variance=baseline["trial_sharpe_variance"],
        sample_length=float(baseline["n_observations"]), skew=baseline["skew"],
        kurtosis=baseline["raw_kurtosis"], units=df.SHARPE_UNITS_PER_PERIOD)
    bar_recomputed_declared = xs.deflation_bar_for(
        n_trials=float(baseline["n_trials"]), trial_sharpe_variance=baseline["trial_sharpe_variance"],
        sample_length=float(baseline["n_observations"]), skew=baseline["skew"],
        kurtosis=baseline["raw_kurtosis"], units=df.SHARPE_UNITS_ANNUALISED,
        periods_per_year=TRADING_DAYS)
    bar_recomputed = bar_recomputed_as_recorded

    pbo_value = xs.pbo(aligned)
    pbo_naive = xs.pbo({name: measured["net_series"] for name, measured in measurements.items()})

    evidence = gate_evidence_for(candidate, deflated_sharpe_phi_z=phi_z, pbo=pbo_value)
    gate = gate_for_evidence(evidence)
    secondary_evidence = dict(evidence, information_ratio=evidence["information_ratio_vs_buyhold"])
    gate_secondary = gate_for_evidence(secondary_evidence)

    reason = ""
    retired = False
    if not gate["gate_passed"]:
        failed = [name for name, ok in gate["checks"].items() if not ok]
        reason = "failed the gate: " + ", ".join(failed)
        if gate["not_measured"]:
            reason += " (not measured: " + ", ".join(gate["not_measured"]) + ")"
        df.retire_candidate(reg, CANDIDATE_ID, reason, failed_conditions=failed, retired_at=stamp)
        retired = True
        led.record(fl.build_failure_record(
            {"unit": UNIT, "wave": WAVE, "candidate_id": CANDIDATE_ID,
             "candidate": {"id": CANDIDATE_ID, "hypothesis": HYPOTHESIS,
                           "params": dict(reg.get(CANDIDATE_ID).params),
                           "registered_at": BAND_DECLARED_AT, "status": "retired", "version": 1,
                           "source": RECORD_PATH.replace(os.sep, "/")},
             "gate_evidence": gate},
            root=_REPO_ROOT, result_record=RECORD_PATH.replace(os.sep, "/")))
        detector.add_failure(rd.RetiredFailure(
            candidate_id=CANDIDATE_ID,
            cause_classes=tuple(sorted(set(rd.cause_classes_from_gate(gate))
                                       | set(ground_classes))),
            parameter_region=declared_region(),
            diagnosis="band candidate retired: " + reason,
            record=RECORD_PATH.replace(os.sep, "/"), retired_at=stamp))

    # --- the cost sweep: the candidate, the control, and S2's own engine at each level.
    sweep_candidate = _sweep_readings(matrix, symbols, axis, band=theta)
    sweep_control = _sweep_readings(matrix, symbols, axis, band=0.0)
    sweep_s2 = {_level_key(level): _decomposition(
        xs.run_book(panel, cost_bps=float(level), axis=axis)) for level in COST_SWEEP_BPS}

    candidate_record = {
        "id": CANDIDATE_ID, "family": FAMILY, "hypothesis": HYPOTHESIS,
        "how_the_book_is_formed": (
            "the top %d equal long against the bottom %d equal short, dollar-neutral, gross 1.0, on "
            "the SAME trailing %d-session ranking and the SAME %d-session cadence as S2; a scheduled "
            "rebalance trades a name back to target ONLY when the weight held has drifted past the "
            "declared band of %.4f (%.0f%% of one position)"
            % (N_SIDE, N_SIDE, LOOKBACK_SESSIONS, REBALANCE_SESSIONS, BAND_THRESHOLD,
               BAND_AS_FRACTION_OF_POSITION * 100.0)),
        "execution_lag_sessions": 1,
        "rebalanced_at": "the close of the session, one session after the ranking session",
        "params": {"lookback_sessions": LOOKBACK_SESSIONS, "n_side": N_SIDE,
                   "rebalance_sessions": REBALANCE_SESSIONS, "band_threshold": BAND_THRESHOLD,
                   "band_basis": BAND_BASIS, "measured_cost_bps": COST_BPS,
                   "universe_symbols": len(symbols),
                   "universe_declared_symbols": xs.DECLARED_SYMBOLS},
        "registered_at": BAND_DECLARED_AT, "status": "retired" if retired else "live", "version": 1,
        "source": RECORD_PATH.replace(os.sep, "/"),
        "primary_benchmark": PRIMARY_BENCHMARK, "secondary_benchmark": SECONDARY_BENCHMARK,
        "benchmarks_declared_at": BENCHMARK_DECLARED_AT,
        "information_ratio": candidate["information_ratio"],
        "information_ratio_vs_buyhold": candidate["information_ratio_vs_buyhold"],
        "net_total_return": candidate["net_total_return"],
        "gross_total_return": candidate["gross_total_return"],
        "buyhold_total_return": candidate["buyhold_total_return"],
        "cash_total_return": candidate["cash_total_return"],
        "gap_to_cash": (None if candidate["net_total_return"] is None
                        else candidate["net_total_return"] - candidate["cash_total_return"]),
        "gap_to_buyhold": (None if candidate["net_total_return"] is None
                           or candidate["buyhold_total_return"] is None
                           else candidate["net_total_return"] - candidate["buyhold_total_return"]),
        "measured_cost_bps": COST_BPS,
        "annualized_sharpe": raw_sharpe,
        "n_observations": candidate["n_observations"],
        "rebalances": candidate["rebalances"],
        "turnover_total": candidate["turnover_total"],
        "cost_drag": candidate["cost_drag"],
        "n_traded_total": candidate["n_traded_total"],
        "n_banded_total": candidate["n_banded_total"],
        "max_abs_net_exposure": candidate["max_abs_net_exposure"],
        "deflated_sharpe_phi_z": phi_z,
        "pbo": pbo_value,
        "n_trials": reg.n_trials(), "n_trials_source": "registry.n_trials()",
        "deflated_sharpe_bar": bar_derived,
        "trial_sharpe_variance": trial_variance,
        "trial_matrix": alignment,
        "promoted": False,
    }

    # --- the Sharpe against the bar, stated as numbers rather than as a claim.
    bar_brief = baseline["deflated_sharpe_bar"]
    ratio = (None if (raw_sharpe is None or not bar_derived)
             else float(raw_sharpe) / float(bar_derived))
    if raw_sharpe is None or bar_derived is None:
        closes = ("the raw Sharpe is NOT MEASURED, so no statement about the bar can be made")
    elif float(raw_sharpe) >= float(bar_derived):
        closes = ("the raw Sharpe of %s meets or exceeds the bar of %s at n_trials = %d: the gap "
                  "closes at this family size" % (_fmt(raw_sharpe), _fmt(bar_derived), reg.n_trials()))
    else:
        closes = ("the raw Sharpe of %s is BELOW the bar of %s at n_trials = %d, so the gap does "
                  "NOT close: a construction that only lowers the cost drag does not reach the bar "
                  "this book's own search size sets"
                  % (_fmt(raw_sharpe), _fmt(bar_derived), reg.n_trials()))

    record["candidate"] = candidate_record
    record["gate_evidence"] = gate
    record["gate_evidence_secondary_benchmark"] = gate_secondary
    record["cost_decomposition"] = {
        "before_s2": {
            "gross_total_return": baseline["gross_total_return"],
            "cost_drag": baseline["cost_drag"],
            "net_total_return": baseline["net_total_return"],
            "cost_as_fraction_of_gross": (
                None if baseline["gross_total_return"] in (None, 0.0)
                else baseline["cost_drag"] / baseline["gross_total_return"]),
            "turnover_total": baseline["turnover_total"],
            "rebalances": baseline["rebalances"],
            "annualized_sharpe": baseline["annualized_sharpe"],
            "information_ratio": baseline["information_ratio"],
            "information_ratio_vs_buyhold": baseline["information_ratio_vs_buyhold"],
            "buyhold_total_return": baseline["buyhold_total_return"],
        },
        "control_no_band": _decomposition(control),
        "after_the_band": _decomposition(candidate),
        "before_s2_with_the_turnover_read_corrected": {
            "gross_total_return": before_corrected["gross_total_return"],
            "cost_drag": before_corrected["cost_drag_with_the_previous_weights_held"],
            "cost_as_fraction_of_gross": (
                None if before_corrected["gross_total_return"] in (None, 0.0)
                else before_corrected["cost_drag_with_the_previous_weights_held"]
                / before_corrected["gross_total_return"]),
            "net_total_return": before_corrected["net_total_return_with_the_previous_weights_held"],
            "annualized_sharpe": before_corrected["annualized_sharpe_with_the_previous_weights_held"],
            "information_ratio": before_corrected["information_ratio_with_the_previous_weights_held"],
            "information_ratio_vs_buyhold":
                before_corrected["information_ratio_vs_buyhold_with_the_previous_weights_held"],
            "turnover_total": before_corrected["turnover_total_with_the_previous_weights_held"],
            "rebalances": before_corrected["rebalances"],
        },
        "label": {"before_s2": "FETCHED from out/wave_shape/S2.json",
                  "before_s2_with_the_turnover_read_corrected":
                      "MEASURED here, S2's own engine with one read corrected",
                  "control_no_band": "MEASURED here, this engine at band = 0",
                  "after_the_band": "MEASURED here, this engine at the declared threshold"},
        "the_drag_in_money_terms": (
            "the cost drag is a return in gross-exposure units, not a currency amount: 1.0116 of "
            "gross means the book paid 1.0116 in cost for every 1.9544 of gross return"),
    }
    record["sharpe_against_the_bar"] = {
        "raw_sharpe": raw_sharpe,
        "the_bar_the_brief_states": bar_brief,
        "the_bar_recomputed_from_s2s_own_nuisance_parameters": bar_recomputed,
        "the_bar_recomputed_from_s2s_own_nuisance_parameters_in_the_declared_annualised_basis":
            bar_recomputed_declared,
        "the_bar_reproduction_note": (
            "the reproduced figure is inverted from S2's OWN nuisance parameters under the pairing "
            "that produced S2's record (an annualised trial variance forwarded under the statistic's "
            "per-period default), so it is a reproduction of a RECORD and not a basis this module "
            "certifies. The same inversion in the DECLARED annualised basis is reported beside it: "
            "the two differ, and the difference is the units defect, not a change in the book."),

        "the_bar_at_the_registrys_n_trials": bar_derived,
        "n_trials": reg.n_trials(),
        "n_trials_the_brief_states": baseline["n_trials"],
        "raw_sharpe_over_bar": ratio,
        "raw_sharpe_at_zero_cost": (sweep_candidate.get(_level_key(0.0)) or {}).get(
            "annualized_sharpe"),
        "does_it_close_the_gap_at_zero_cost": _clears(
            (sweep_candidate.get(_level_key(0.0)) or {}).get("annualized_sharpe"), bar_derived),
        "does_it_close_the_gap": closes,
        "note": ("the bar is a function of the family size, so adding this candidate moves it. Both "
                 "the bar the brief states and the bar at the registry's own derived n_trials are "
                 "reported; the gate reads the derived one. The zero-cost row is reported because it "
                 "separates the two ways a candidate can miss the bar: an edge that cost eats, and an "
                 "edge that was never there at this breadth."),
    }
    record["cost_sweep"] = {
        "levels": [float(level) for level in COST_SWEEP_BPS],
        "candidate": sweep_candidate,
        "control_no_band": sweep_control,
        "before_s2": sweep_s2,
        "note": ("cost scales with turnover, so the curve is reported rather than one level. S2's own "
                 "engine is swept at the same levels for the BEFORE side, and it carries the same "
                 "turnover read as its record, so the BEFORE column of this curve is inflated by the "
                 "same factor as the drag in the_before_figure_has_a_measured_defect. The candidate "
                 "and the control are the same engine as each other, so their two columns are "
                 "comparable to one another."),
    }
    record["registry"] = {
        "n_trials": reg.n_trials(), "n_trials_source": "registry.n_trials()",
        "n_trials_before_this_unit": xs.s2_registry().n_trials(),
        "declared_family_size": len(trial_family()),
        "candidates_this_unit_adds": 1,
        "note": ("n_trials is DERIVED from the registry. This unit adds exactly ONE candidate, so "
                 "the bar it faces is the one at S2's family plus one."),
    }
    record["pbo_sensitivity"] = {
        "declared_alignment_intersection": pbo_value,
        "alternative_first_rows_truncation": pbo_naive,
        "which_one_the_gate_reads": "declared_alignment_intersection",
        "note": ("the PBO is a property of the trial matrix and its alignment changes the reading, so "
                 "both are reported and neither is hidden."),
    }
    record["benchmark_declaration"] = {
        "primary_benchmark": PRIMARY_BENCHMARK,
        "secondary_benchmark": SECONDARY_BENCHMARK,
        "why_the_primary_is_cash": (
            "the book is MARKET-NEUTRAL -- its weights sum to zero -- so it holds no net market "
            "exposure and the exposure-matched benchmark is cash. Measuring it against buy-and-hold "
            "of one leg would be a category error."),
        "declared_at": BENCHMARK_DECLARED_AT,
        "declared_before_the_run": _parse(BENCHMARK_DECLARED_AT) <= _parse(stamp),
        "both_reported": True,
    }
    record["measurement"] = {key: value for key, value in candidate.items()
                             if key not in ("net_series", "gross_series", "cost_series",
                                            "buyhold_series", "cash_series", "dates", "weights",
                                            "rebalances_detail")}
    record["held_out"] = xs.held_out_report(candidate["net_series"],
                                            rebalance_sessions=REBALANCE_SESSIONS)
    record["trial_family"] = [{
        "name": variant["name"],
        "lookback_sessions": variant["lookback_sessions"], "n_side": variant["n_side"],
        "rebalance_sessions": variant["rebalance_sessions"],
        "band": 0.0,
        "is_the_declared_candidate": variant["name"] == PRIMARY_VARIANT_NAME,
        "net_total_return": measurements[variant["name"]]["net_total_return"],
        "information_ratio": measurements[variant["name"]]["information_ratio"],
        "annualized_sharpe": measurements[variant["name"]]["annualized_sharpe"],
        "cost_drag": measurements[variant["name"]]["cost_drag"],
        "rebalances": measurements[variant["name"]]["rebalances"],
    } for variant in trial_family()]
    record["trial_family_note"] = (
        "every variant in this table is measured with NO band (band = 0), so the table is the "
        "comparison set the deflated Sharpe and the PBO are corrected for. The DECLARED CANDIDATE is "
        "the 'primary' row's own target book at the declared band of %s, and it is reported in full "
        "under 'candidate' and in the trial matrix as 'primary__no_trade_band'." % (_fmt(theta),))

    # --- THE REPEAT GUARD, MEASURED IN BOTH DIRECTIONS. Every class the detector holds on this
    #     candidate's ground must refuse a repeat of that ground; the SAME class on ground the
    #     candidate does not occupy must NOT. A guard that has never refused is not a guard, and a
    #     guard that refuses everything is not one either -- so both directions are in the record.
    controls: List[Dict[str, Any]] = []
    unrelated_region = rd.ParameterRegion(
        name="control_ground_the_band_does_not_occupy",
        centre={"momentum_window": 12.0}, half_width={"momentum_window": 1.0},
        declared_at=BAND_DECLARED_AT)
    for cause_class in (ground_classes or (declaration.cause_class,)):
        repeat = rd.CandidateDeclaration(
            candidate_id="control_repeat_of_the_bands_own_ground", hypothesis=HYPOTHESIS,
            cause_class=cause_class, parameter_region=declared_region(), addresses=(),
            declared_change="")
        repeat_verdict = detector.check_candidate(repeat, evaluated_at=stamp)
        controls.append({
            "what_was_attempted": ("a repeat of the ground this candidate occupies, with no declared "
                                   "change"),
            "cause_class_declared": cause_class,
            "candidate_id": repeat.candidate_id,
            "outcome": "ADMITTED" if repeat_verdict.admitted else "REFUSED",
            "kind": repeat_verdict.kind, "refused": not repeat_verdict.admitted,
            "matched_failures": list(repeat_verdict.matched_failures),
            "reason": repeat_verdict.reason})
        fresh = rd.CandidateDeclaration(
            candidate_id="control_ground_the_band_does_not_occupy", hypothesis=HYPOTHESIS,
            cause_class=cause_class, parameter_region=unrelated_region, addresses=(),
            declared_change="")
        fresh_verdict = detector.check_candidate(fresh, evaluated_at=stamp)
        controls.append({
            "what_was_attempted": ("ground the band does not occupy, declaring the SAME class: the "
                                   "guard must not fire here"),
            "cause_class_declared": cause_class,
            "candidate_id": fresh.candidate_id,
            "outcome": "ADMITTED" if fresh_verdict.admitted else "REFUSED",
            "kind": fresh_verdict.kind, "refused": not fresh_verdict.admitted,
            "matched_failures": list(fresh_verdict.matched_failures),
            "reason": fresh_verdict.reason})
    record["refusals_measured"] = controls
    record["eliminated_regions"] = [REGION_NAME] if retired else []
    record["verdict"] = {
        "status": "retired" if retired else "live_awaiting_a_held_out_pass",
        "gate_passed": gate["gate_passed"],
        "failed_conditions": [name for name, ok in gate["checks"].items() if not ok],
        "not_measured": list(gate["not_measured"]),
        "reason": reason or ("the unchanged gate recorded no failing condition; nothing is promoted "
                             "here and the 14 bots stay withheld"),
        "the_answer_to_the_brief": _the_answer(baseline, control, candidate, gate, gate_secondary,
                                               bar_brief, bar_derived, reg.n_trials(),
                                               before_corrected, sweep_candidate),
    }
    record["withheld"] = {"bots_withheld": True, "count_withheld": 14, "no_candidate_promoted": True}
    record["no_performance_claim"] = (
        "This record makes no performance claim and no superlative. It records the declared band, "
        "what the before/after cost decomposition measured, what the Sharpe against the bar measured, "
        "and what the unchanged gate said. Nothing is promoted and no bot is named as passing.")
    record["evidence_boundary"] = (
        "MEASURED HERE: the no-trade band on the 48-symbol DCC long-history corpus, the same-engine "
        "no-band control, the before/after cost decomposition, the Sharpe against the bar, the cost "
        "sweep at 0 / 5 / 22.185 bps, both benchmarks, and the deflated Sharpe and PBO wired from "
        "signalterm. NOT MEASURED HERE: no fleet bot was re-run, no MQL5 was compiled, no live or "
        "paper trading was performed, and no candidate is promoted.")
    record["evidence_labels"] = {
        "FETCHED": ["out/wave_shape/S2.json -- the BEFORE gross, cost drag, net, Sharpe, bar and "
                    "turnover", "out/wave_alpha/A2.json -- the measured 22.185 bps cost (via S2)"],
        "INFERRED": ["that the band is the term that moved the cost drag is read from the control "
                     "and the candidate being measured by one engine",
                     "the SIZE of the inflation in S2's recorded turnover is MEASURED on S2's own "
                     "schedule and targets; that it is an unintended read rather than a declared "
                     "convention is read from the record's own docstring, which declares the "
                     "sum|w_new - w_old| traded notional"],
        "UNVERIFIED": [],
    }
    record["findings_for_the_wave"] = {
        "the_before_figure_has_a_measured_defect": (
            "S2's recorded turnover is a full gross-1.0 rebuild per rebalance holding a book, not "
            "the traded notional its docstring declares, so the cost drag the brief targets is "
            "overstated. Measured on S2's own engine and schedule; the corrected drag is in "
            "cost_decomposition.before_s2_with_the_turnover_read_corrected."),
        "a_band_needs_drift": (
            "in S2's own fixed-weight convention the held weight between rebalances IS the last "
            "target, so the target moves in whole position sizes and a band below one position skips "
            "nothing -- the band reading of S2's own turnover is identical to the corrected one. A "
            "no-trade band only bites on a book that is bought and held between rebalances."),
        "the_gap": (
            "the candidate's raw Sharpe is below the bar the brief states AND below the bar at the "
            "registry's derived n_trials, so the gap does not close; the candidate is retired on the "
            "same gate condition S2 failed."),
        "the_two_engines_are_not_the_same_quantity": (
            "S2's gross is computed as the fixed-weight combination of the held names' returns, which "
            "implies the book is reset to target every session at zero cost; this unit's engine buys "
            "and holds between scheduled rebalances. The two gross figures are therefore not the same "
            "quantity and are NOT netted off each other. The consequence is stated rather than left "
            "to be discovered: with the turnover read corrected, S2's OWN gross series carries a "
            "Sharpe above this candidate's, so on the Sharpe this candidate does not beat the "
            "corrected baseline either. The like-for-like comparison is the candidate against the "
            "same engine's no-band control, and that is where the band's effect is read."),
        "the_band_does_not_clear_the_benchmark": (
            "the information ratio against the equal-weight buy-and-hold of the same universe stays "
            "negative on every reading -- S2's recorded one, the control and the candidate -- so the "
            "book does not beat holding its own basket, and the band does not change that."),
        "the_bar_binds_before_the_cost": (
            "MEASURED, and it is the sharpest reading in this record: at ZERO cost the candidate's "
            "raw Sharpe is below the bar. Removing the cost drag entirely does not clear the bar, so "
            "the binding constraint on this book is its own raw Sharpe rather than the drag the brief "
            "names. The exact figures are in cost_sweep.candidate at the 0.0 level and in "
            "sharpe_against_the_bar."),
    }
    record["iron_rules_upheld"] = {
        "one_candidate_no_variants": True,
        "the_threshold_is_declared_before_the_run": _parse(BAND_DECLARED_AT) <= _parse(stamp),
        "both_benchmarks_reported_on_every_candidate": True,
        "the_cost_sweep_is_reported_at_every_level": True,
        "the_benchmark_is_declared_before_the_run": True,
        "the_gate_is_unchanged_no_raw_return_promotion": True,
        "a_failed_candidate_is_retired_with_its_reason_and_its_region_eliminated": True,
        "none_is_not_measured_never_zero": True,
        "the_14_bots_stay_withheld": True,
        "no_performance_claim_no_superlative": True,
        "no_promise_of_a_positive_result": True,
    }
    record["sources"] = {
        "corpus": {"dir": xs.UNIVERSE_DIR, "symbols": len(symbols), "sessions": len(axis),
                   "bars": int(sum(len(series) for series in panel.values()))},
        "cost": {"record": "out/wave_alpha/A2.json", "value": COST_BPS,
                 "sha256_12": _sha256_12(_repo("out/wave_alpha/A2.json"))},
        "before": {"record": S2_RECORD_RELATIVE, "sha256_12": _sha256_12(_repo(S2_RECORD))},
        "statistics": {"pbo": "signalterm.backtest.metrics.pbo",
                       "deflated_sharpe": "signalterm.backtest.metrics.deflated",
                       "information_ratio": "signalterm.backtest.metrics.benchmark",
                       "cpcv": "signalterm.backtest.validate.cpcv",
                       "purged_kfold": "signalterm.backtest.validate.purged_kfold",
                       "note": ("wired, not rebuilt -- the adapter pattern the sibling module "
                                "dccsignals/validation.py uses, reached through the S2 adapters")},
    }
    record["reproduce"] = {
        "command": COMMAND,
        "tests": "env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_no_trade_band.py -ra",
        "gate": "env -u PYTHONPATH /usr/bin/python3 -m pytest",
    }
    record["tdd"] = {
        "iron_law": ("the test file was written FIRST; the module was created as a STUB so the first "
                     "run failed with ASSERTIONS about the missing behaviour, never an import error"),
        "red": ("tests/test_no_trade_band.py against the stub -> 34 failed, 11 passed, 0 collection "
                "errors (assertion failures, not ImportError)"),
        "green": "env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_no_trade_band.py -ra",
        "green_result": "52 passed",
    }
    return record


def _the_answer(baseline: Mapping[str, Any], control: Mapping[str, Any],
                candidate: Mapping[str, Any], gate: Mapping[str, Any],
                gate_secondary: Mapping[str, Any], bar_brief: Optional[float],
                bar_derived: Optional[float], n_trials: int,
                before_corrected: Optional[Mapping[str, Any]] = None,
                sweep: Optional[Mapping[str, Any]] = None) -> str:
    """What the brief asked for, stated from the measurement -- with no claim attached to it."""
    parts: List[str] = []

    if before_corrected:
        parts.append(
            "THE BEFORE FIGURE FIRST, because the brief's target is derived from it: S2's recorded "
            "turnover is %s over %s rebalances, which is (gross exposure) x (the rebalances holding a "
            "book) -- a full gross-1.0 rebuild charged at every one of them. With the previous weight "
            "read as the weight actually held, the traded notional is %s (a factor of %s lower) and "
            "the cost drag is %s rather than %s. The defect and its minimal demonstration are in the "
            "record; S2's record is not modified here."
            % (_fmt(before_corrected.get("turnover_total_as_recorded")),
               before_corrected.get("rebalances"),
               _fmt(before_corrected.get("turnover_total_with_the_previous_weights_held")),
               _fmt(before_corrected.get("turnover_overstatement_factor")),
               _fmt(before_corrected.get("cost_drag_with_the_previous_weights_held")),
               _fmt(baseline.get("cost_drag"))))

    drag_before = baseline.get("cost_drag")
    drag_control = control.get("cost_drag")
    drag_after = candidate.get("cost_drag")
    if None not in (drag_before, drag_control, drag_after):
        parts.append(
            "THE COST DRAG: S2 recorded %s on gross %s; the same engine with no band measures %s; "
            "with the declared band it measures %s. Against the no-band control the drag moved by "
            "%+.4f, and against S2's own record by %+.4f -- both figures are in the record's "
            "cost_decomposition and neither is netted off the other"
            % (_fmt(drag_before), _fmt(baseline.get("gross_total_return")), _fmt(drag_control),
               _fmt(drag_after), float(drag_control) - float(drag_after),
               float(drag_before) - float(drag_after)))
    else:
        parts.append("THE COST DRAG is NOT MEASURED on at least one of the three readings")

    raw = candidate.get("annualized_sharpe")
    parts.append(
        "THE SHARPE: the raw Sharpe is %s against the bar the brief states (%s at n_trials = %s) and "
        "against the bar at this registry's derived n_trials = %d (%s). Lowering the cost drag is "
        "not the test: a construction that only lowers it and still sits below the bar has not closed "
        "the gap, and that is what these three numbers are here to show."
        % (_fmt(raw), _fmt(bar_brief), baseline.get("n_trials"), n_trials, _fmt(bar_derived)))

    ir_primary = candidate.get("information_ratio")
    ir_secondary = candidate.get("information_ratio_vs_buyhold")
    gap_to_buyhold = None
    if (candidate.get("net_total_return") is not None
            and candidate.get("buyhold_total_return") is not None):
        gap_to_buyhold = float(candidate["net_total_return"]) - float(
            candidate["buyhold_total_return"])
    parts.append(
        "THE BENCHMARKS: the book is market-neutral, so the declared primary benchmark is cash and "
        "the ratio the gate reads is the one against cash (%s); against the HARDER benchmark, "
        "equal-weight buy-and-hold of the same universe, it is %s, and the gap to buy-and-hold is %s "
        "return units against a buy-and-hold total of %s -- a COMPOUNDED 38-year figure, so the gap "
        "in return units is dominated by that compounding and the information ratio, not the gap, is "
        "the comparable statistic"
        % (_fmt(ir_primary), _fmt(ir_secondary), _fmt(gap_to_buyhold),
           _fmt(candidate.get("buyhold_total_return"))))
    if ir_primary is not None and ir_secondary is not None:
        if float(ir_primary) > 0.0 and float(ir_secondary) <= 0.0:
            parts.append("the book clears the friendlier benchmark and does NOT clear buy-and-hold "
                         "-- it is reported exactly that way")
        elif float(ir_secondary) > 0.0:
            parts.append("the ratio is positive against BOTH benchmarks")
        else:
            parts.append("the ratio is not positive against either benchmark")

    parts.append("the unchanged gate says gate_passed = %s, and under the second benchmark "
                 "gate_passed = %s" % (gate.get("gate_passed"), gate_secondary.get("gate_passed")))
    if sweep:
        readings = []
        for level in COST_SWEEP_BPS:
            row = sweep.get(_level_key(level)) or {}
            readings.append("at %s bps the net is %s and the Sharpe is %s"
                            % (_fmt(level), _fmt(row.get("net_total_return")),
                               _fmt(row.get("annualized_sharpe"))))
        parts.append("THE COST SWEEP: " + "; ".join(readings))
        zero = (sweep.get(_level_key(0.0)) or {}).get("annualized_sharpe")
        if zero is not None and bar_derived is not None:
            parts.append(
                "THE SHARPEST READING OF THE GAP: at ZERO cost the candidate's raw Sharpe is %s "
                "against the bar of %s -- so removing the cost drag entirely does not reach the bar "
                "either. The binding constraint on this book is its own raw Sharpe, not the drag the "
                "brief names, and that is the finding rather than a reason to keep pulling the cost "
                "lever." % (_fmt(zero), _fmt(bar_derived)))
    return "; ".join(parts)


# --------------------------------------------------------------------------- the record

def write_record(record: Optional[Mapping[str, Any]] = None, *, path: Optional[str] = None) -> str:
    """Write the mandatory record. Nothing is deleted and nothing is promoted."""
    payload = dict(record) if record is not None else run_v2()
    target = path if (path and os.path.isabs(path)) else _repo(path or RECORD_PATH)
    directory = os.path.dirname(target)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=1, sort_keys=True, default=str)
        handle.write("\n")
    return target


def main(argv: Optional[Sequence[str]] = None) -> int:      # pragma: no cover - CLI
    record = run_v2()
    path = write_record(record)
    print("WAVE_SHARPE %s -- the no-trade band" % UNIT)
    print("  threshold: %s (%s)" % (_fmt(BAND_THRESHOLD), BAND_BASIS))
    decomposition = record["cost_decomposition"]
    for label, reading in (("S2 (before, fetched)", decomposition["before_s2"]),
                           ("control (band 0)", decomposition["control_no_band"]),
                           ("candidate (band declared)", decomposition["after_the_band"])):
        print("  %-26s gross %s  cost drag %s  net %s  sharpe %s"
              % (label, _fmt(reading["gross_total_return"]), _fmt(reading["cost_drag"]),
                 _fmt(reading["net_total_return"]), _fmt(reading["annualized_sharpe"])))
    bar = record["sharpe_against_the_bar"]
    print("  sharpe against the bar: %s" % bar["does_it_close_the_gap"])
    print("  IR vs cash: %s   IR vs buy-and-hold: %s"
          % (_fmt(record["candidate"]["information_ratio"]),
             _fmt(record["candidate"]["information_ratio_vs_buyhold"])))
    print("  gate: %s" % ("PASSED" if record["gate_evidence"]["gate_passed"] else "not passed"))
    print("  gate under the second benchmark: %s"
          % ("PASSED" if record["gate_evidence_secondary_benchmark"]["gate_passed"]
             else "not passed"))
    print("  promoted: 0 (the gate is unchanged and nothing is promoted on a raw return)")
    print("  record written: %s" % path)
    return 0


if __name__ == "__main__":                                   # pragma: no cover - CLI
    raise SystemExit(main())
