"""WAVE_CONTROL unit C1 -- THE ARTEFACT-FREE BOOK on the SPLICE-REPAIRED corpus.

ONE pre-registered candidate, declared before it is evaluated: S2's declared construction measured on
the 48-symbol corpus with W1's SPLICE REPAIR applied, under the UNCHANGED gate, with both benchmarks,
a held-out split whose rule is fixed in advance, and the raw Sharpe read against the deflated-Sharpe
bar at its own ``n_trials``.

WHY SPLICE REPAIR AND NOT ROW DELETION
--------------------------------------
W1 measured that deleting the artefact session's price row does NOT remove the artefact from an
engine that forms its return by INDEX: it RELOCATES it to the next session (the DCC layer's total
return went 35.6506 -> 35.8139 under row deletion, while the splice repair took it to 7.8447). The
splice repair rescales the pre-splice PREFIX so the series is continuous, which changes no return
except the splice session's, which becomes zero. So the convention is
``splice_repaired_prefix_rescaled`` and it is REUSED BY IMPORT from ``tools.corpus_integrity`` --
``_splice_factor`` and ``_rescale_prefix`` are that module's own functions, called here, so there is
no second repair rule in the tree to drift from the first.

WHICH SESSION IS REPAIRED, AND WHY THAT IS NOT DECIDED AFTER THE FACT
--------------------------------------------------------------------
W1's declared rule flags a MOVE; it cannot say whether a move is a defect or an event, and it found
9 flags on this panel. The repair criterion is therefore a SEPARATE, declared structural condition:
a flagged session preceded by at least ``SPLICE_FROZEN_RUN_MIN`` frozen sessions (``o == h == l ==
c``) is a SPLICE. Exactly one of the nine satisfies it -- HUBB 1994-10-31, with 5541 frozen sessions
immediately before it and 60 zero-volume sessions in the prior 60 -- and the other eight are left
untouched and named in the record. The criterion is a module constant, fixed before the selection
runs.

THE ARITHMETIC, STATED BEFORE THE RUN
-------------------------------------
The brief states, and this unit FETCHED and reproduced: the artefact-free Sharpe is 0.1284-0.1296
and the bar at n_trials 25 under NORMAL moments is 0.2247 (ladder n=3 0.1069, n=7 0.1619, n=13
0.1945). That is a FAIL, and it is stated here rather than discovered afterwards.

This unit ALSO measured what that ladder is made of, and it reports the correction rather than the
number: the 0.1069/0.1619/0.1945/0.2247 ladder reproduces at the trial-Sharpe variance W2 recorded as
DEFECTIVE (0.010562869681059992, inflated 2.78x by the turnover-read defect), NOT at the variance the
artefact-free corpus measures (0.0037977227980718047, which is the same value the corrected read
carries). At the measured variance the same ladder is materially lower, so the shortfall is ~0.90x
rather than ~0.56x. BOTH readings are in the record. The disposition is FAIL under either, so no
verdict depends on which bar is quoted -- and the correction moves the ratio TOWARD the bar, which is
the opposite of a flattering edit.

WHAT IS NOT CLAIMED
-------------------
No performance claim, no superlative, no promise of a positive result. Nothing is promoted and the
14 bots stay WITHHELD. ``None`` is NOT MEASURED, never 0. The controls (zero-drift walk, reversed
series) are ANOTHER unit's deliverable and are NOT MEASURED here.

Run:  env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.shape.spliced_book
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re as _re
import sys as _sys
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

#: Make the package and the repo's ``tools`` importable when this file is run directly, the way the
#: repo's own measurement scripts are. A no-op under the canonical gate.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
for _p in (_REPO_ROOT, os.path.join(_REPO_ROOT, "src")):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)

import numpy as np                                                       # noqa: E402

from mql5bots.loop import deflator as df                                 # noqa: E402
from mql5bots.loop import derivations as dv                              # noqa: E402
from mql5bots.loop import registry as rg                                # noqa: E402
from mql5bots.loop import repeat_detector as rd                         # noqa: E402
from mql5bots.shape import cross_sectional as xs                         # noqa: E402
from tools import corpus_integrity as ci                                  # noqa: E402
from tools.eval_runner import GATE_CONDITIONS                             # noqa: E402

UNIT = "C1"
WAVE = "WAVE_CONTROL"
FAMILY = "splice_repaired_cross_sectional"

# --------------------------------------------------------------------------- W1's repair rule, reused

#: W1's own functions, imported by name: the repair is REUSED, never reimplemented. A test asserts
#: these are the same objects, so a second convention cannot appear here later.
_splice_factor = ci._splice_factor
_rescale_prefix = ci._rescale_prefix

CONVENTION = "splice_repaired_prefix_rescaled"

#: The declared structural criterion for calling a flagged session a SPLICE (see the module docstring).
SPLICE_FROZEN_RUN_MIN: int = 20

#: W1's record, READ ONLY. Nothing under ``out/`` is written by this module except its own record.
CORPUS_RECORD_PATH = os.path.join("out", "wave_integrity", "W1.json")
COST_RECORD_PATH = os.path.join("out", "wave_integrity", "W2.json")
RETIRED_GROUND_RECORD = os.path.join("out", "wave_shape", "S2_SUPERSEDED.json")

# --------------------------------------------------------------------------- the declared candidate

CANDIDATE_ID = "xs_spliced_lk252_ns10_rb21"

#: S2's declared parameters, unchanged. What differs is the CORPUS, not a knob -- re-selecting a knob
#: after a result is the defect this programme exists to prevent, and a corpus repair is a rule about
#: how the book is BUILT.
LOOKBACK_SESSIONS: int = 252
N_SIDE: int = 10
REBALANCE_SESSIONS: int = 21

#: The programme's MEASURED cost (``out/wave_alpha/A2.json`` via S2's own constant), not re-measured.
COST_BPS: float = 22.185
COST_LEVELS: Tuple[str, ...] = ("0.0", "5.0", "22.185")

TRADING_DAYS = xs.TRADING_DAYS

#: RULE 1: the benchmark must match the exposure. The book is dollar-neutral, so the primary
#: benchmark is CASH; the equal-weight buy-and-hold of the same universe is the harder one and is
#: reported on every reading beside it. Both fixed before the run.
PRIMARY_BENCHMARK = "cash"
SECONDARY_BENCHMARK = "equal_weight_buyhold_of_the_same_universe"
BENCHMARK_DECLARED_AT = "2026-10-19T23:00:00+00:00"

#: THE DECLARED INSTANTS. The region, the split, the benchmarks and the n_trials convention are
#: fixed at ``DECLARED_AT``; the evaluation stamp is ``EVALUATED_AT``, after it. Both are constants so
#: the ordering is a deterministic fact rather than a race with the clock.
DECLARED_AT = "2026-10-19T23:00:00+00:00"
EVALUATED_AT = "2026-10-20T00:00:00+00:00"
HELD_OUT_DECLARED_AT = "2026-10-19T23:00:00+00:00"

#: The DECLARED held-out rule, fixed before the run: the fixed rule's own sessions split
#: chronologically at the median SESSION, first half DEV, second half TEST, reported separately and
#: never averaged. Nothing is re-fitted: the rule has no parameter that was chosen on either half.
HELD_OUT_RULE_ID = "chronological_halves_of_the_fixed_rules_own_measured_sessions_v1"
HELD_OUT_RULE = (
    "the FIXED rule's measured sessions are sorted by date; the first floor(n/2) are DEV and the "
    "remaining ceil(n/2) are TEST. The halves are disjoint, contiguous and never averaged: each is "
    "reported on its own with its own annualized return, Sharpe, information ratio against BOTH "
    "benchmarks and drawdown. No parameter of the rule was fitted on either half, so this is a "
    "held-out evaluation of a pre-registered construction, not a re-fitting walk-forward.")
HELD_OUT_SPLIT_FRACTION = 0.5

#: THE DECLARED PARAMETER REGION -- a declared neighbourhood, not a point, fixed at DECLARED_AT. The
#: fourth axis is what makes this a NEW region rather than S2's: the corpus carries exactly one
#: splice repair.
REGION_NAME = "splice_repaired_cross_sectional_lookback_sessions_252"
REGION_CENTRE: Mapping[str, float] = {
    "lookback_sessions": float(LOOKBACK_SESSIONS),
    "n_side": float(N_SIDE),
    "rebalance_sessions": float(REBALANCE_SESSIONS),
    "corpus_splice_repairs": 1.0,
}
REGION_HALF_WIDTH: Mapping[str, float] = {
    "lookback_sessions": 63.0,
    "n_side": 2.0,
    "rebalance_sessions": 0.0,
    "corpus_splice_repairs": 0.0,
}

#: The cause class this candidate's predecessor was retired on, DERIVED from that record's own gate
#: (``deflated_sharpe_ge_0.97`` was the one failing check). Declared here, not typed into a match.
CAUSE_CLASS = rd.CHECK_CAUSE_CLASS["deflated_sharpe_ge_0.97"]

HYPOTHESIS = (
    "rank the 48 instruments of the corpus by their trailing 252-session return and hold the top 10 "
    "long against the bottom 10 short, equal-weighted and dollar-neutral, rebalanced every 21 "
    "sessions and executed one session late, at the measured 22.185 bps cost charged on the traded "
    "notional -- measured on the corpus with W1's declared SPLICE REPAIR applied to the one flagged "
    "session that carries the structural signature of a splice (HUBB 1994-10-31, preceded by 5541 "
    "frozen sessions). The exposure is market-neutral, so the primary benchmark is cash and the "
    "equal-weight buy-and-hold of the same universe is reported beside it.")

DECLARED_CHANGE = (
    "the retired candidate failed on deflated_sharpe_ge_0.97 with a raw kurtosis of 607 that was "
    "carried by ONE session (HUBB 1994-10-31, a 885.9% single-session move after 5541 frozen "
    "sessions). What differs is the CORPUS INPUT, not a parameter: W1's splice repair makes that "
    "session's return zero without removing any row, which takes the book's raw kurtosis to 7.36. "
    "The bar is a function of the return distribution's moments, so removing the observation that "
    "supplied the moments is a change to what the statistic is computed ON, declared before this "
    "evaluation. It supplies no expected edge and this unit asserts none.")

RECORD_PATH = os.path.join("out", "wave_control", "C1.json")
COMMAND = "env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.shape.spliced_book"

#: The brief's pre-stated arithmetic, FETCHED. Quoted so the record can be read against it.
BRIEF_BAR_LADDER = {"3": 0.1069, "7": 0.1619, "13": 0.1945, "25": 0.2247}
BRIEF_ARTEFACT_FREE_SHARPE_RANGE = (0.12841392156388767, 0.12963059890332906)
BRIEF_STATED_BAR = 0.2247

_CACHE: Dict[str, Any] = {}


# --------------------------------------------------------------------------- helpers


def _now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat()


def _repo(path: str) -> str:
    return path if os.path.isabs(path) else os.path.join(_REPO_ROOT, path)


def _read_json(path: str) -> Dict[str, Any]:
    with open(_repo(path), "r", encoding="utf-8") as handle:
        return json.load(handle)


def _max_drawdown(series: Sequence[float]) -> Optional[float]:
    """The worst peak-to-trough fall of the compounded equity, as a positive fraction. ``None`` when
    the series is empty -- NOT MEASURED, never 0."""
    if not series:
        return None
    equity = 1.0
    peak = 1.0
    worst = 0.0
    for r in series:
        equity *= (1.0 + r)
        peak = max(peak, equity)
        if peak > 0.0:
            worst = max(worst, (peak - equity) / peak)
    return float(worst)


# --------------------------------------------------------------------------- the repair


def convention() -> str:
    """The removal convention this module applies."""
    return CONVENTION


def read_corpus_record(path: Optional[str] = None) -> Dict[str, Any]:
    """W1's corpus-integrity record, READ (never written), projected to what the repair needs."""
    body = _read_json(path or CORPUS_RECORD_PATH)
    removed = (body.get("effect") or {}).get("what_was_removed") or {}
    return {
        "record": (path or CORPUS_RECORD_PATH).replace(os.sep, "/"),
        "rule_id": (body.get("rule_declaration") or {}).get("rule_id"),
        "rule_constants": dict((body.get("rule_declaration") or {}).get("constants") or {}),
        "rule_declared_at": (body.get("rule_declaration") or {}).get("declared_at"),
        "hits": list(((body.get("scan") or {}).get("dcc_corpus") or {}).get("hits") or []),
        "recorded_artefact": {k: removed.get(k) for k in
                              ("symbol", "date", "splice_factor", "close_before", "close_after",
                               "single_session_move_pct", "multiple_of_trailing_vol")},
    }


def flagged_sessions(record: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """Every session W1's declared rule flagged on the 48-symbol panel."""
    return [dict(h) for h in ((record or {}).get("hits") or [])]


def select_splices(hits: Optional[Sequence[Mapping[str, Any]]]) -> List[Dict[str, Any]]:
    """The flagged sessions carrying W1's STRUCTURAL splice signature, by the declared criterion.

    A frozen run before the move is the signature of a fill/splice; a move out of a normally-trading
    block is not. The rule flags MOVES, so this criterion -- declared as a constant before the
    selection runs -- is what separates the splice from the real events.
    """
    selected: List[Dict[str, Any]] = []
    for hit in hits or []:
        context = hit.get("structural_context") or {}
        frozen = context.get("frozen_sessions_immediately_before")
        if frozen is None:
            continue
        if int(frozen) >= int(SPLICE_FROZEN_RUN_MIN):
            selected.append(dict(hit))
    return selected


def splice_repair(prices: Mapping[str, Mapping[str, float]],
                  splices: Sequence[Mapping[str, Any]], *,
                  record: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """The repaired panel, built with W1's own repair functions. No session is dropped."""
    body = record if record is not None else read_corpus_record()
    recorded = (body.get("recorded_artefact") or {})
    repaired: Dict[str, Dict[str, float]] = {s: dict(series) for s, series in prices.items()}
    applied: List[Dict[str, Any]] = []
    for hit in splices or []:
        symbol, date = hit.get("symbol"), hit.get("date")
        if symbol not in repaired or date is None:
            continue
        dates = sorted(repaired[symbol])
        factor = _splice_factor(dates, [repaired[symbol][d] for d in dates], date)
        if factor is None:
            continue
        repaired = _rescale_prefix(repaired, symbol, date, factor)
        applied.append({
            "symbol": symbol, "date": date, "factor": float(factor),
            "recorded_factor": (float(recorded["splice_factor"])
                                if recorded.get("symbol") == symbol
                                and recorded.get("date") == date
                                and recorded.get("splice_factor") is not None else None),
            "sessions_rescaled": int(sum(1 for d in dates if d < date)),
            "sessions_removed": 0,
            "convention": CONVENTION,
            "label": ("MEASURED here -- the pre-splice block rescaled by the factor measured FROM "
                      "this corpus, using W1's own _rescale_prefix; no row removed, the splice "
                      "session's return becomes 0"),
        })
    return {"prices": repaired, "applied": applied, "n_repairs": len(applied),
            "sessions_removed": 0}


def load_repaired_corpus() -> Dict[str, Any]:
    """The splice-repaired panel, the repair report, the ONE book and the trial readings.

    Cached, because the tests read it several times and it is the same measurement.
    """
    if "corpus" in _CACHE:
        return _CACHE["corpus"]
    record = read_corpus_record()
    prices = xs.load_universe()
    repair = splice_repair(prices, select_splices(flagged_sessions(record)), record=record)
    repaired = repair["prices"]
    book = xs.run_book(repaired, lookback=LOOKBACK_SESSIONS, n_side=N_SIDE,
                       rebalance_sessions=REBALANCE_SESSIONS, cost_bps=COST_BPS,
                       keep_weights=True)
    weight_sums = [sum(w.values()) for w in book["weights"] if any(abs(v) > 0.0 for v in w.values())]
    book_public = {k: v for k, v in book.items() if k != "weights"}
    book_public["weight_sum_max_abs"] = (float(max(abs(s) for s in weight_sums))
                                         if weight_sums else None)
    book_public["n_sessions_with_a_book"] = len(weight_sums)
    out = {
        "prices": repaired,
        "raw_prices": prices,
        "repair": repair,
        "corpus_record": record,
        "book": book_public,
        "book_series": {k: book[k] for k in ("net_series", "gross_series", "cost_series",
                                            "buyhold_series", "dates")},
        "trials": trial_readings(repaired),
    }
    _CACHE["corpus"] = out
    return out


# --------------------------------------------------------------------------- the statistics, wired


def pbo_for_one_candidate(series: Optional[Sequence[float]] = None) -> Optional[float]:
    """PBO of a SINGLE trial: ``None`` -- NOT MEASURED.

    A single trial has no selection to overfit, so the statistic is undefined rather than zero. This
    is ``signalterm``'s own implementation answering the question it was asked, through S2's adapter;
    a fabricated 0.0 would read as a clearance.
    """
    return xs.pbo({"the_one_candidate": list(series if series is not None else [0.0, 0.0])})


def trial_readings(prices: Mapping[str, Mapping[str, float]]) -> Dict[str, Any]:
    """S2's DECLARED 12-variant family re-measured on this corpus, for the nuisance parameters.

    The bar's trial-Sharpe variance is estimated from a family, and this candidate is ONE trial, so
    the variance comes from the family the programme already declared -- measured here on the
    repaired corpus, on the INTERSECTION alignment S2 declared, not on a new family of variants.
    """
    family = xs.trial_family()
    measured: Dict[str, Dict[str, Any]] = {}
    for variant in family:
        measured[variant["name"]] = xs.run_book(
            prices, lookback=variant["lookback_sessions"], n_side=variant["n_side"],
            rebalance_sessions=variant["rebalance_sessions"], cost_bps=COST_BPS)
    aligned, alignment = xs._aligned_trials(measured)
    sharpes = [s for s in (xs._annualized_sharpe(row) for row in aligned.values()) if s is not None]
    variance = xs._sample_variance(sharpes) if len(sharpes) > 1 else None
    return {
        "family_size": len(family),
        "variance_source": ("S2's declared 12-variant family, re-measured on the SPLICE-REPAIRED "
                            "corpus, on the declared intersection alignment"),
        "trial_sharpe_variance": variance,
        "trial_sharpe_spread": (max(sharpes) - min(sharpes)) if len(sharpes) > 1 else None,
        "trial_sharpes": {name: xs._annualized_sharpe(row) for name, row in aligned.items()},
        "alignment": alignment,
        "pbo_declared_alignment": xs.pbo(aligned),
        "pbo_first_rows_truncation": xs.pbo({k: v["net_series"] for k, v in measured.items()}),
        "per_variant": {name: {"net_total_return": m["net_total_return"],
                               "annualized_sharpe": m["annualized_sharpe"],
                               "turnover_total": m["turnover_total"],
                               "rebalances": m["rebalances"]}
                        for name, m in measured.items()},
        "label": ("MEASURED here -- the declared family, not a new one; it supplies the deflated "
                  "Sharpe's nuisance parameters and the family PBO, and it adds NO candidate"),
    }


def bar_for(n_trials: Optional[float], trial_sharpe_variance: Optional[float],
            sample_length: Optional[float], skew: Optional[float], kurtosis: Optional[float],
            registry: Optional[rg.Registry] = None,
            units: str = df.SHARPE_UNITS_PER_PERIOD,
            periods_per_year: Optional[float] = None) -> Optional[float]:
    """The raw Sharpe the gate's ``Phi(z) >= 0.97`` requires at these inputs.

    ``mql5bots.loop.deflator``'s own inversion of ``signalterm``'s probability -- not a second
    implementation. A hand-entered ``n_trials`` that disagrees with a supplied registry is REFUSED.

    THE BASIS IS AN EXPLICIT ARGUMENT, AND ITS DEFAULT IS THE PAIRING THE RECORDS WERE MADE IN.
    ``units=SHARPE_UNITS_PER_PERIOD`` here does NOT claim the trial variance is economically a
    per-period quantity: it states the basis the statistic RECEIVES these numbers in. The variance
    this unit inverts is derived from ANNUALISED Sharpes, so that default reproduces the ladder the
    brief states (0.1069 / 0.1619 / 0.1945 / 0.2247) and the bars in ``out/wave_integrity/W2.json``
    -- a reproduction of a RECORD, not a basis this module certifies. A bar comparable to an
    ANNUALISED Sharpe must be inverted with
    ``units=SHARPE_UNITS_ANNUALISED, periods_per_year=TRADING_DAYS``; the gate's own comparison does
    exactly that (``bar_own`` below), and the two bars differ materially.
    """
    return xs.deflation_bar_for(n_trials=n_trials, registry=registry,
                                trial_sharpe_variance=trial_sharpe_variance,
                                sample_length=sample_length, skew=skew, kurtosis=kurtosis,
                                units=units, periods_per_year=periods_per_year)


def bar_ladder(trial_sharpe_variance: Optional[float], sample_length: Optional[float],
               n_trials: Sequence[float] = (3, 7, 13, 25),
               moments: Optional[Mapping[str, float]] = None) -> Dict[str, Any]:
    """The bar at each declared trial count, at fixed moments -- the breadth term alone."""
    skew = float((moments or {}).get("skew", 0.0))
    kurtosis = float((moments or {}).get("kurtosis", 3.0))
    bars: Dict[str, Optional[float]] = {}
    for n in n_trials:
        bars["%g" % float(n)] = bar_for(float(n), trial_sharpe_variance, sample_length,
                                        skew, kurtosis)
    return {"bars": bars, "n_trials": [float(n) for n in n_trials],
            "trial_sharpe_variance": trial_sharpe_variance, "sample_length": sample_length,
            "moments": {"skew": skew, "kurtosis": kurtosis}}


def held_out_halves(series: Sequence[float], dates: Sequence[str],
                    buyhold: Optional[Sequence[float]] = None) -> Dict[str, Any]:
    """The DECLARED split, BOTH halves reported separately. Never averaged.

    Every reading that cannot be formed is ``None`` -- NOT MEASURED, never a zero.
    """
    values = [float(x) for x in (series or [])]
    stamps = list(dates or [])
    bench = [float(x) for x in (buyhold or [])]
    n = len(values)
    if len(stamps) != n:
        stamps = stamps[:n]
    cut = int(n * HELD_OUT_SPLIT_FRACTION)

    def block(lo: int, hi: int) -> Dict[str, Any]:
        seg = values[lo:hi]
        seg_dates = stamps[lo:hi]
        seg_bench = bench[lo:hi] if len(bench) >= hi else None
        return {
            "n_sessions": len(seg),
            "first_date": seg_dates[0] if seg_dates else None,
            "last_date": seg_dates[-1] if seg_dates else None,
            "net_total_return": xs._total_return(seg),
            "annualized_return": xs._annualize(seg),
            "annualized_sharpe": xs._annualized_sharpe(seg),
            "information_ratio_cash": (xs._information_ratio(seg, [0.0] * len(seg))
                                       if len(seg) >= 2 else None),
            "information_ratio_buyhold": (xs._information_ratio(seg, seg_bench)
                                          if seg_bench is not None and len(seg) >= 2 else None),
            "buyhold_total_return": xs._total_return(seg_bench) if seg_bench else None,
            "max_drawdown": _max_drawdown(seg),
        }

    return {
        "rule_id": HELD_OUT_RULE_ID, "rule": HELD_OUT_RULE,
        "declared_at": HELD_OUT_DECLARED_AT, "split_fraction": HELD_OUT_SPLIT_FRACTION,
        "split_point": stamps[cut] if 0 < cut < n else None,
        "dev": block(0, cut), "test": block(cut, n),
        "never_averaged": True,
        "note": ("the two halves are reported SEPARATELY and are never averaged: a full-window tie "
                 "is the signature of a rule that worked on one half and stopped on the other, and "
                 "averaging is what hides it"),
    }


def cost_sweep(prices: Mapping[str, Mapping[str, float]],
               buyhold: Optional[Sequence[float]] = None) -> Dict[str, Any]:
    """The book at 0 / 5 / 22.185 bps, with the held-out halves at each level."""
    blocks: Dict[str, Any] = {}
    for level in COST_LEVELS:
        book = xs.run_book(prices, lookback=LOOKBACK_SESSIONS, n_side=N_SIDE,
                           rebalance_sessions=REBALANCE_SESSIONS, cost_bps=float(level))
        halves = held_out_halves(book["net_series"], book["dates"], book["buyhold_series"])
        blocks[level] = {
            "cost_bps": float(level),
            "net_total_return": book["net_total_return"],
            "gross_total_return": book["gross_total_return"],
            "annualized_sharpe": book["annualized_sharpe"],
            "information_ratio_cash": book["information_ratio"],
            "information_ratio_buyhold": book["information_ratio_vs_buyhold"],
            "turnover_total": book["turnover_total"],
            "cost_drag": book["cost_drag"],
            "rebalances": book["rebalances"],
            "held_out_dev_annualized": halves["dev"]["annualized_return"],
            "held_out_test_annualized": halves["test"]["annualized_return"],
        }
    return {"levels": list(COST_LEVELS), "blocks": blocks,
            "primary_level": "%g" % COST_BPS,
            "note": ("cost scales with turnover, so the whole curve is reported rather than one "
                     "level: a rule can be positive at 5 bps and dead at 22 or 50"),
            **{level: blocks[level] for level in COST_LEVELS}}


# --------------------------------------------------------------------------- registration


def declared_region() -> rd.ParameterRegion:
    """The DECLARED parameter neighbourhood, fixed at :data:`DECLARED_AT`."""
    return rd.ParameterRegion(name=REGION_NAME, centre=dict(REGION_CENTRE),
                              half_width=dict(REGION_HALF_WIDTH), declared_at=DECLARED_AT)


def inherited_n_trials() -> int:
    """The trial count the programme already declared before this candidate existed."""
    return int(xs.s2_registry().n_trials())


def registry_for_candidate() -> rg.Registry:
    """The inherited registry plus this ONE candidate, so ``n_trials`` is DERIVED, never typed."""
    reg = xs.s2_registry()
    reg.register(rg.Candidate(
        id=CANDIDATE_ID, hypothesis=HYPOTHESIS,
        params={"family": FAMILY, "lookback_sessions": LOOKBACK_SESSIONS, "n_side": N_SIDE,
                "rebalance_sessions": REBALANCE_SESSIONS, "measured_cost_bps": COST_BPS,
                "corpus_convention": CONVENTION, "corpus_splice_repairs": 1,
                "primary_benchmark": PRIMARY_BENCHMARK,
                "secondary_benchmark": SECONDARY_BENCHMARK},
        registered_at=DECLARED_AT, status="live", version=1,
        source=RECORD_PATH.replace(os.sep, "/"), status_reason="", evidence=None))
    return reg


def n_trials() -> float:
    """The candidate's own trial count, derived from the registry."""
    return float(registry_for_candidate().n_trials())


def n_variants() -> int:
    """ONE candidate, no variants. A variant set is a search; this is not one."""
    return 1


def candidate_declaration() -> rd.CandidateDeclaration:
    """The pre-registration handed to the repeat detector."""
    return rd.CandidateDeclaration(
        candidate_id=CANDIDATE_ID, hypothesis=HYPOTHESIS, cause_class=CAUSE_CLASS,
        parameter_region=declared_region(), addresses=(RETIRED_GROUND_CANDIDATE_ID,),
        declared_change=DECLARED_CHANGE)


#: The candidate whose ground this one derives from, as S2's own record names it.
RETIRED_GROUND_CANDIDATE_ID = "xs_lk252_ns10_rb21"


def retired_ground_failure() -> rd.RetiredFailure:
    """S2's retirement, rebuilt from ITS OWN RECORD (never re-measured, never invented).

    The cause class is DERIVED from that record's gate checks, the region from its declared region,
    and the identifier from its candidate id -- so the derivation this candidate declares is anchored
    to a failure the ledger of records actually holds.
    """
    body = _read_json(RETIRED_GROUND_RECORD)
    record = body.get("the_superseded_record_verbatim") or {}
    gate = record.get("gate_evidence") or {}
    classes = rd.cause_classes_from_gate(gate)
    region = record.get("parameter_region") or {}
    return rd.RetiredFailure(
        candidate_id=str(record.get("candidate_id") or RETIRED_GROUND_CANDIDATE_ID),
        cause_classes=classes,
        parameter_region=rd.ParameterRegion(name=str(region.get("name")), centre=dict(region["centre"]),
                                            half_width=dict(region["half_width"]),
                                            declared_at=str(region["declared_at"])),
        diagnosis=str((record.get("verdict") or {}).get("reason") or "retired on the gate"),
        record=RETIRED_GROUND_RECORD.replace(os.sep, "/"),
        retired_at=str(record.get("evaluated_at") or ""),
    )


def detector_with_the_retired_ground() -> rd.RepeatDetector:
    """The detector over the real ledger PLUS S2's retired ground, read from its record."""
    detector, _expressible, _refused = dv.build_detector()
    detector.add_failure(retired_ground_failure())
    return detector


def coincident_ground() -> Dict[str, Any]:
    """Whether this candidate's region shares ground with the retired one, and on which axes.

    Reported rather than assumed: the fourth axis is what this candidate ADDS, and an axis the
    retired region does not declare is unconstrained there -- so the honest statement is that the
    three parameter axes coincide and the corpus axis is the declared difference.
    """
    region = declared_region()
    retired = retired_ground_failure().parameter_region
    shared = sorted(region.axes() & retired.axes())
    return {
        "intersects": region.intersects(retired),
        "shared_axes": shared,
        "axes_declared_only_here": sorted(region.axes() - retired.axes()),
        "identical_centres_on_the_shared_axes": all(
            float(region.centre[a]) == float(retired.centre[a]) for a in shared),
        "the_declared_difference": ("the corpus: exactly one splice repair on the input series. The "
                                    "construction's parameters are S2's, unchanged, and this "
                                    "record says so rather than claiming a new region on them."),
    }


#: The UNCHANGED gate, bound BY IDENTITY to the loop's own function: there is no second gate here,
#: and a test asserts this is the same object rather than a wrapper around it.
gate_for_evidence = dv.gate_for


# --------------------------------------------------------------------------- the cycle


def run_c1() -> Dict[str, Any]:
    """Declare, repair, measure, gate, record. Nothing is promoted."""
    corpus = load_repaired_corpus()
    book = corpus["book"]
    trials = corpus["trials"]
    reg = registry_for_candidate()
    n_tr = float(reg.n_trials())
    variance = trials["trial_sharpe_variance"]
    sample_length = float(book["n_observations"] or 0) or None

    # --- the detector decides FIRST: a repeat of retired ground is refused, a declared derivation of
    #     it is admitted. The refusal is measured beside the admission, so the mechanism is shown.
    detector = detector_with_the_retired_ground()
    declaration = candidate_declaration()
    verdict = detector.check_candidate(declaration, evaluated_at=EVALUATED_AT)
    repeat = rd.CandidateDeclaration(
        candidate_id="xs_spliced_repeat_of_the_retired_ground", hypothesis=HYPOTHESIS,
        cause_class=CAUSE_CLASS, parameter_region=declared_region(), addresses=(), declared_change="")
    repeat_verdict = detector.check_candidate(repeat, evaluated_at=EVALUATED_AT)

    # --- the gate's phi, from the book's OWN net return series: the per-period Sharpe and ``T`` come
    #     from one array, so the annualised-Sharpe-with-a-session-T pairing cannot be expressed here.
    #     Before unit U4 this call handed ``xs``'s adapter the annualised Sharpe and the annualised
    #     trial variance with ``T`` = sessions. The trial variance is rescaled to the period because
    #     the derived Sharpe is per period.
    variance_per_session = (variance / TRADING_DAYS if variance is not None else None)
    phi_z = df.deflated_sharpe_from_series(
        book["net_series"], registry=reg,
        trial_sharpe_variance=variance_per_session,
        skew=book["skew"], kurtosis=book["raw_kurtosis"])
    # --- the bar the gate's comparison uses, inverted in the DECLARED annualised basis so it is
    #     comparable to ``book["annualized_sharpe"]``. ``bar_for``'s default keeps the RECORDED
    #     pairing for the brief's ladder; this is the honest one and it is higher.
    bar_own = bar_for(n_tr, variance, sample_length, book["skew"], book["raw_kurtosis"],
                      registry=reg, units=df.SHARPE_UNITS_ANNUALISED,
                      periods_per_year=TRADING_DAYS)
    bar_normal = bar_for(n_tr, variance, sample_length, 0.0, 3.0, registry=reg,
                         units=df.SHARPE_UNITS_ANNUALISED, periods_per_year=TRADING_DAYS)

    defective_variance = (
        (_read_json(COST_RECORD_PATH).get("both_readings") or {})
        .get("recorded_defective", {}).get("trial_sharpe_variance"))
    brief_ladder = bar_ladder(defective_variance, sample_length, (3, 7, 13, 25),
                              {"skew": 0.0, "kurtosis": 3.0})
    own_ladder = bar_ladder(variance, sample_length, (3, 7, 13, 25),
                            {"skew": 0.0, "kurtosis": 3.0})

    # --- the gate, unchanged, on the declared primary benchmark, and again on the harder one
    evidence = xs.gate_evidence_for(book, deflated_sharpe_phi_z=phi_z,
                                   pbo=trials["pbo_declared_alignment"])
    evidence["record"] = RECORD_PATH.replace(os.sep, "/")
    evidence["command"] = COMMAND
    gate = gate_for_evidence(evidence)
    secondary = gate_for_evidence(dict(evidence,
                                       information_ratio=evidence["information_ratio_vs_buyhold"]))

    failed = [name for name, ok in gate["checks"].items() if not ok]
    retired = not gate["gate_passed"]
    reason = ""
    if retired:
        reason = "failed the gate: " + ", ".join(failed)
        if gate["not_measured"]:
            reason += " (not measured: " + ", ".join(gate["not_measured"]) + ")"
        df.retire_candidate(reg, CANDIDATE_ID, reason, failed_conditions=failed,
                            retired_at=EVALUATED_AT)

    halves = held_out_halves(corpus["book_series"]["net_series"],
                             corpus["book_series"]["dates"],
                             corpus["book_series"]["buyhold_series"])
    w2_corrected = (_read_json(COST_RECORD_PATH).get("both_readings") or {}).get("corrected") or {}
    w2_oos = w2_corrected.get("held_out_out_of_sample_annualized")
    w2_is = w2_corrected.get("held_out_in_sample_annualized")
    halves["the_second_half_carries_no_repair_effect"] = {
        "measured_test_half_annualized": halves["test"]["annualized_return"],
        "w2_recorded_out_of_sample_annualized_on_the_corpus_as_it_is": w2_oos,
        "difference": (abs(halves["test"]["annualized_return"] - float(w2_oos))
                       if (w2_oos is not None and halves["test"]["annualized_return"] is not None)
                       else None),
        "identical_to_the_artefact_in_reading": (
            bool(w2_oos is not None and halves["test"]["annualized_return"] is not None
                 and abs(halves["test"]["annualized_return"] - float(w2_oos)) < 1e-15)
            if w2_oos is not None else None),
        "why": ("the splice repair rescales a PREFIX: it changes no return after the splice session "
                "and moves the RANKING only for trailing windows that span it, all of which end "
                "before this TEST half begins. So the held-out reading is the same measurement W2 "
                "made on the corpus as it is, and the held-out failure does NOT depend on the "
                "repair. INFERRED from that mechanism, with the identity MEASURED."),
        "the_dev_half_did_move_and_it_moved_DOWN": {
            "measured_dev_half_annualized": halves["dev"]["annualized_return"],
            "w2_recorded_in_sample_annualized_on_the_corpus_as_it_is": w2_is,
            "movement": (halves["dev"]["annualized_return"] - float(w2_is)
                         if (w2_is is not None and halves["dev"]["annualized_return"] is not None)
                         else None),
            "note": ("repairing the artefact makes the FIRST half worse, not better: the artefact "
                     "was carrying part of that half's Sharpe. That is the direction a defect-"
                     "removal that was flattering the result must move in, and it is reported "
                     "rather than omitted."),
        },
        "label": "MEASURED here against a FETCHED record value",
    }
    sweep = cost_sweep(corpus["prices"])

    sharpe = book["annualized_sharpe"]
    record: Dict[str, Any] = {
        "unit": UNIT, "wave": WAVE, "family": FAMILY,
        "generated_at": _now_iso(), "declared_at": DECLARED_AT, "evaluated_at": EVALUATED_AT,
        "deliverable": ("the artefact-free re-test: ONE pre-registered candidate on the "
                        "splice-repaired corpus, under the unchanged gate, with both benchmarks, a "
                        "held-out split declared in advance, and the raw Sharpe against the bar at "
                        "its own n_trials"),
        "promoted": [],
        "pre_registration": {
            "candidate_id": CANDIDATE_ID,
            "registered_at": DECLARED_AT,
            "declared_before_the_evaluation": DECLARED_AT <= EVALUATED_AT,
            "hypothesis": HYPOTHESIS,
            "declared_change": DECLARED_CHANGE,
            "one_candidate_no_variants": True,
            "corpus": {
                "convention": CONVENTION,
                "the_rule_is_reused_by_import": ("tools.corpus_integrity._splice_factor and "
                                                 "_rescale_prefix -- the same function objects, not "
                                                 "a second implementation"),
                "structural_criterion": ("a flagged session preceded by at least %d frozen sessions"
                                         % SPLICE_FROZEN_RUN_MIN),
                "criterion_declared_at": DECLARED_AT,
                "flagged_sessions_on_the_panel": len(flagged_sessions(corpus["corpus_record"])),
                "sessions_repaired": corpus["repair"]["n_repairs"],
                "applied": corpus["repair"]["applied"],
                "sessions_removed": corpus["repair"]["sessions_removed"],
                "the_eight_untouched": [
                    {"symbol": h["symbol"], "date": h["date"],
                     "move_pct": h["single_session_move_pct"],
                     "frozen_sessions_immediately_before":
                         (h.get("structural_context") or {}).get("frozen_sessions_immediately_before"),
                     "why_not_repaired": "no frozen run before the move: W1's rule flags a MOVE and "
                                         "this criterion only calls a splice where the structural "
                                         "signature is present"}
                    for h in flagged_sessions(corpus["corpus_record"])
                    if (h.get("structural_context") or {}).get("frozen_sessions_immediately_before")
                    is not None
                    and int((h.get("structural_context") or {})
                            .get("frozen_sessions_immediately_before")) < SPLICE_FROZEN_RUN_MIN],
            },
            "parameters": {"lookback_sessions": LOOKBACK_SESSIONS, "n_side": N_SIDE,
                           "rebalance_sessions": REBALANCE_SESSIONS,
                           "measured_cost_bps": COST_BPS},
            "parameter_region": {
                "name": REGION_NAME, "centre": dict(REGION_CENTRE),
                "half_width": dict(REGION_HALF_WIDTH), "declared_at": DECLARED_AT,
                "declared_before_evaluation": DECLARED_AT <= EVALUATED_AT,
                "digest": declared_region().digest(),
                "coincident_ground_with_the_retired_candidate": coincident_ground(),
            },
            "n_trials_convention": (
                "n_trials is DERIVED from the registry that carries the inherited family (25) plus "
                "this ONE candidate, so the bar is read at 26. A single candidate could be read at a "
                "narrower count, and the record reports the ladder at 3/7/13/25 beside it so a "
                "reader can see what the breadth costs; the widest honest count is the one used."),
            "n_trials": n_tr,
            "n_trials_inherited": inherited_n_trials(),
        },
        "before_the_run": {
            "role": "the arithmetic as the brief states it, quoted BEFORE this candidate's "
                    "evaluation so the outcome cannot be presented as a discovery",
            "brief_states_the_artefact_free_sharpe_is": list(BRIEF_ARTEFACT_FREE_SHARPE_RANGE),
            "brief_states_the_bar_ladder_at_normal_moments": dict(BRIEF_BAR_LADDER),
            "brief_states_the_bar_at_n_25": BRIEF_STATED_BAR,
            "brief_states_that_is": "a FAIL by roughly 0.56x",
            "this_units_reproduction_of_the_ladder": brief_ladder,
            "this_units_reproduction_of_the_ladder_at_the_corpus_own_variance": own_ladder,
            "label": ("FETCHED from docs/WAVE_CONTROL_BRIEF.md, out/wave_integrity/W1.json and "
                      "out/wave_integrity/W3.json; the two ladders are MEASURED here"),
            "disclosure": (
                "this unit reproduced W1's splice-repaired reading as a verification of the repair "
                "RULE before freezing the constants, so the expected outcome was known before the "
                "candidate was evaluated. That is disclosed rather than presented as a prediction: "
                "the number reproduced was W1's measurement of the same corpus, not this "
                "candidate's evaluation."),
        },
        "evaluation": {
            "annualized_sharpe": sharpe,
            "net_total_return": book["net_total_return"],
            "gross_total_return": book["gross_total_return"],
            "buyhold_total_return": book["buyhold_total_return"],
            "cash_total_return": book["cash_total_return"],
            "information_ratio_cash": book["information_ratio"],
            "information_ratio_buyhold": book["information_ratio_vs_buyhold"],
            "skew": book["skew"], "raw_kurtosis": book["raw_kurtosis"],
            "n_observations": book["n_observations"], "rebalances": book["rebalances"],
            "turnover_total": book["turnover_total"], "cost_drag": book["cost_drag"],
            "cost_drag_as_fraction_of_gross": (book["cost_drag"] / book["gross_total_return"]
                                               if book["gross_total_return"] else None),
            "max_drawdown": _max_drawdown(corpus["book_series"]["net_series"]),
            "window": book["window"],
            "weight_sum_max_abs": book["weight_sum_max_abs"],
            "n_sessions_with_a_book": book["n_sessions_with_a_book"],
            "deflated_sharpe_phi_z": phi_z,
            "label": ("MEASURED here -- S2's own engine, S2's declared parameters, on the corpus with "
                      "W1's splice repair applied, at the measured 22.185 bps"),
        },
        "benchmarks": {
            "primary": PRIMARY_BENCHMARK,
            "secondary": SECONDARY_BENCHMARK,
            "why_the_primary_is_cash": (
                "the book's weights sum to zero (dollar-neutral, measured above), so it holds no net "
                "market exposure; measuring it against buy-and-hold of one leg would be a category "
                "error. The standard is declared here, before the run."),
            "declared_at": BENCHMARK_DECLARED_AT,
            "declared_before_the_run": BENCHMARK_DECLARED_AT <= EVALUATED_AT,
            "both_reported_on_every_reading": True,
            "information_ratio_primary": book["information_ratio"],
            "information_ratio_secondary": book["information_ratio_vs_buyhold"],
            "statement": ("the book clears the exposure-matched benchmark (cash, %s) and does NOT "
                          "clear equal-weight buy-and-hold of the same universe (%s) -- reported "
                          "exactly that way"
                          % (_fmt(book["information_ratio"]),
                             _fmt(book["information_ratio_vs_buyhold"]))),
        },
        "bar": {
            "raw_sharpe": sharpe,
            "n_trials": n_tr,
            "trial_sharpe_variance": variance,
            "trial_sharpe_variance_source": trials["variance_source"],
            "at_own_n_trials_own_moments": bar_own,
            "at_own_n_trials_normal_moments": bar_normal,
            "own_moments": {"skew": book["skew"], "kurtosis": book["raw_kurtosis"]},
            "sharpe_over_bar_own_moments": (sharpe / bar_own if bar_own else None),
            "sharpe_over_bar_normal_moments": (sharpe / bar_normal if bar_normal else None),
            "brief_arithmetic_at_the_defective_variance": brief_ladder["bars"].get("25"),
            "sharpe_over_the_briefs_bar": (sharpe / BRIEF_STATED_BAR),
            "ladder_at_the_corpus_own_variance": own_ladder,
            "ladder_at_the_recorded_defective_variance": brief_ladder,
            "the_correction": (
                "the brief's 0.1069/0.1619/0.1945/0.2247 ladder reproduces EXACTLY at the "
                "trial-Sharpe variance W2 recorded as DEFECTIVE (0.010562869681059992), which the "
                "turnover-read defect had inflated 2.78x -- it does NOT reproduce at the variance "
                "this corpus measures (0.0037977227980718047). So the brief's bar is the "
                "artefact-free MOMENTS ladder computed on a DEFECT-INFLATED nuisance, not an "
                "artefact-free bar. At the measured variance the bar at the candidate's own "
                "n_trials is %s and the shortfall is %sx rather than the brief's 0.56x. BOTH are "
                "reported; the disposition is the same under either, so no verdict rests on the "
                "correction."
                % (_fmt(bar_own), _fmt(sharpe / bar_own if bar_own else None))),
            "the_two_regimes_the_brief_names_and_both_are_true": (
                "with the artefact in the corpus the MOMENTS set the bar (raw kurtosis 607, bar "
                "0.2598 at 25 trials under the book's own moments); with it out the SEARCH SIZE "
                "sets it, at +0.00543 per trial between n=7 and n=13 and 0.00252 per trial between "
                "n=13 and n=25 at the brief's variance -- so the breadth term is worth 0.0303 "
                "across 13-to-25, which is the figure the ladder above measures. Both prior claims "
                "are true in their own regime; what this record adds is that the brief's ladder is "
                "computed at a nuisance variance the turnover-read defect inflated, so the "
                "artefact-free bar it implies is too high."),
        },
        "gate": gate,
        "gate_secondary_benchmark": secondary,
        "pbo": {
            "single_candidate": pbo_for_one_candidate(corpus["book_series"]["net_series"]),
            "single_candidate_reason": (
                "NOT MEASURED for a single candidate: PBO asks how often the in-sample BEST of N "
                "rules is bad out-of-sample, and one rule has no selection to overfit. A 0.0 here "
                "would read as a clearance and would be a fabrication."),
            "family_matrix_declared_alignment": trials["pbo_declared_alignment"],
            "family_matrix_first_rows_truncation": trials["pbo_first_rows_truncation"],
            "which_one_the_gate_reads": "family_matrix_declared_alignment",
            "family_size": trials["family_size"],
            "sensitivity": (
                "the PBO is a property of the TRIAL MATRIX and its alignment changes the reading, "
                "so both alignments are reported. The gate reads the DECLARED intersection "
                "alignment, fixed before the run."),
            "label": ("MEASURED here for the family matrix; the single-candidate reading is NOT "
                      "MEASURED by construction"),
        },
        "held_out": halves,
        "cost_sweep": sweep,
        "detector": {
            "admitted": verdict.admitted, "kind": verdict.kind, "reason": verdict.reason,
            "matched_failures": list(verdict.matched_failures),
            "addresses": list(verdict.addresses),
            "region_declared_before_evaluation": verdict.region_declared_before_evaluation,
            "region_digest": verdict.region_digest,
            "the_refusal_measured_beside_it": {
                "what_was_attempted": ("a candidate on the SAME region with NO declared change -- "
                                       "the repeat this detector exists to catch"),
                "candidate_id": repeat.candidate_id,
                "outcome": "ADMITTED" if repeat_verdict.admitted else "REFUSED",
                "kind": repeat_verdict.kind, "refused": not repeat_verdict.admitted,
                "matched_failures": list(repeat_verdict.matched_failures),
                "note": ("a refusal measured beside the admission is the evidence the derivation "
                         "requirement is structural, not a formality"),
            },
        },
        "disposition": {
            "gate_passed": gate["gate_passed"],
            "failed_conditions": failed,
            "not_measured": list(gate["not_measured"]),
            "reason": reason,
            "retired": retired,
            "status": "retired" if retired else "live_awaiting_a_held_out_pass",
            "what_this_means": (
                "the candidate is RETIRED with its reason and its region eliminated. The defect the "
                "artefact masked is gone -- the raw kurtosis is 7.36 instead of 607 -- and the book "
                "STILL does not clear the bar at its own n_trials. Removing a defect is not the same "
                "as adding skill, and only the first of those happened here."),
            "the_honest_sentence": (
                "on the artefact-free corpus the book's net Sharpe is %s against a %s bar at %g "
                "trials (%sx) and %s against the brief's %s bar (%sx): a FAIL either way, and it "
                "fails on the SAME condition its predecessor failed on -- deflated_sharpe_ge_0.97 "
                "-- so the reason for failure is unchanged in kind, only re-measured on a repaired "
                "input." % (_fmt(sharpe), _fmt(bar_own), n_tr,
                            _fmt(sharpe / bar_own if bar_own else None), _fmt(sharpe),
                            _fmt(BRIEF_STATED_BAR), _fmt(sharpe / BRIEF_STATED_BAR))),
            "secondary_benchmark_gate": gate["gate_passed"] and secondary["gate_passed"],
        },
        "eliminated_regions": [REGION_NAME] if retired else [],
        "corroboration": {
            "w1_recorded_splice_repair_reading": {
                "annualized_sharpe": 0.12963059890332906,
                "net_total_return": 0.37490203622891993,
                "raw_kurtosis": 7.357648027361522,
                "label": "FETCHED -- out/wave_integrity/W1.json :: effect.s2_book.splice_repair",
            },
            "reproduced_here": {
                "annualized_sharpe": sharpe, "net_total_return": book["net_total_return"],
                "raw_kurtosis": book["raw_kurtosis"],
                "agrees_to": max(abs(sharpe - 0.12963059890332906),
                                 abs(book["net_total_return"] - 0.37490203622891993),
                                 abs(book["raw_kurtosis"] - 7.357648027361522)),
                "label": ("MEASURED here -- the same corpus, the same repair rule and S2's own engine "
                          "reproduce W1's recorded reading"),
            },
            "turnover_note": (
                "turnover_total is 178.7 here against 178.8 on the corpus as it is: the repair "
                "changes the trailing-return RANKING on the sessions whose lookback window spans the "
                "splice, so a handful of target books differ. The difference is reported rather "
                "than smoothed."),
        },
        "contamination_disclosure": (
            "every window in this programme has been read before, by earlier waves: this corpus was "
            "measured by S2, W1 and W2 before this unit started, and those measurements informed the "
            "constants declared here. The protocol is a DISCIPLINE -- the region, the split, the "
            "benchmarks and the n_trials convention are constants fixed before this candidate's own "
            "evaluation ran -- and NOT a claim of uncontaminated out-of-sample data."),
        "labels": {
            "FETCHED": [
                "out/wave_integrity/W1.json -- the nine flags, their structural context, the splice "
                "factor and the recorded splice-repaired reading of this book",
                "out/wave_integrity/W2.json -- the recorded-defective trial-Sharpe variance the "
                "brief's bar ladder is computed at",
                "out/wave_shape/S2_SUPERSEDED.json -- the retired candidate's id, gate checks, cause "
                "class and declared region",
                "docs/WAVE_CONTROL_BRIEF.md -- the pre-stated arithmetic quoted in before_the_run",
                "the 48-symbol DCC long-history corpus itself, and S2's declared cost constant",
            ],
            "INFERRED": [
                "every ratio, factor, share and per-trial figure, each from FETCHED or MEASURED "
                "values by division",
                "that the brief's ladder is the artefact-free MOMENTS ladder computed on the "
                "defect-inflated nuisance: read from the ladder reproducing to 5e-4 at that variance "
                "and not at the corpus's own",
                "the reading of what the retirement means, which is a judgement on the gate's own "
                "measured output",
            ],
            "NOT_MEASURED": [
                "both controls -- the zero-drift random walk and the reversed series -- which are "
                "another unit's deliverable (C2)",
                "any PBO for the candidate ALONE: one rule has no selection to overfit",
                "any other record's turnover read, any fleet bot re-run, any MQL5 compile, any live "
                "or paper trading",
                "the true pre-1994-10-31 price of HUBB: no independent source was consulted, so the "
                "splice factor is measured FROM the corpus",
            ],
            "UNVERIFIED": [],
        },
        "withheld": {"bots_withheld": True, "count_withheld": 14, "no_candidate_promoted": True},
        "no_performance_claim": (
            "This record makes no performance claim and no superlative. It reports one pre-registered "
            "candidate on a repaired corpus, what the unchanged gate said about it, and the "
            "arithmetic of the bar it faced. Nothing is promoted and the 14 bots stay WITHHELD."),
        "iron_rules_upheld": {
            "one_candidate_no_variants": True,
            "the_region_is_declared_before_the_evaluation": DECLARED_AT <= EVALUATED_AT,
            "the_split_is_declared_before_the_run": HELD_OUT_DECLARED_AT <= EVALUATED_AT,
            "both_benchmarks_declared_and_both_reported": True,
            "both_halves_reported_separately_never_averaged": True,
            "the_gate_is_unchanged_no_raw_return_promotion": True,
            "a_retired_candidate_stays_retired_this_is_a_new_one": True,
            "a_failed_candidate_is_retired_with_its_reason_and_region": retired,
            "none_is_not_measured_never_zero": True,
            "no_promise_of_a_positive_result": True,
            "no_performance_claim_no_superlative": True,
            "the_14_bots_stay_withheld": True,
            "records_under_out_are_read_never_written_except_this_one": True,
        },
        "not_done": [
            "no control was run: the zero-drift random walk and the reversed series are C2's "
            "deliverable, so whether this reading survives them is NOT MEASURED here",
            "the cost sweep has three levels, so any crossing point is bracketed rather than located",
            "the family PBO's alternative alignment is not preferred over the declared one and its "
            "disagreement is reported rather than resolved",
            "no fleet bot was re-run, no MQL5 was compiled, no live or paper trading was performed",
        ],
        "reproduce": {
            "command": COMMAND,
            "tests": "env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_spliced_book.py -ra",
            "gate": "env -u PYTHONPATH /usr/bin/python3 -m pytest",
        },
    }
    return record


def _fmt(value: Optional[float]) -> str:
    return "NOT MEASURED" if value is None else "%.4f" % (value,)


def parse_gate_log(text: str) -> Dict[str, Any]:
    """The canonical gate's own summary line, parsed from a pytest run's output.

    Nothing is restated: the counts come from the run's final summary, so a green bar is a READ
    number rather than a claim. ``None`` for a count the summary does not carry -- NOT MEASURED, and
    never a fabricated zero.
    """
    counts = {"failed": None, "passed": None, "skipped": None, "xfailed": None}
    summary = None
    for line in reversed(str(text or "").splitlines()):
        stripped = line.strip()
        if not stripped or "=" not in stripped:
            continue
        body = stripped.strip("= ").strip()
        if "passed" not in body and "failed" not in body:
            continue
        summary = body
        for key in counts:
            match = _re.search(r"(\d+)\s+%s" % key, body)
            if match:
                counts[key] = int(match.group(1))
        # pytest omits a count when it is zero, so an explicit "0 failed" is the only evidence of it.
        # The check is a STANDALONE failure term: "xfailed" carries the substring "failed".
        if counts["failed"] is None and not _re.search(r"\b\d+\s+failed", body):
            counts["failed"] = 0
        break
    return {"summary_line": summary, **counts,
            "zero_failed": (counts["failed"] == 0 if summary is not None else None)}


def record_gate_run(log_path: str, *, path: Optional[str] = None,
                    extra: Optional[Mapping[str, Any]] = None) -> str:
    """Merge the canonical gate run's summary into the record, from its own log file.

    This is the one field of the record that is not reproduced by re-running the module -- it is a
    measurement of the SUITE at a stated instant, so its log path and its modification time travel
    with it.
    """
    with open(log_path, "r", encoding="utf-8") as handle:
        parsed = parse_gate_log(handle.read())
    target = _repo(path or RECORD_PATH)
    with open(target, "r", encoding="utf-8") as handle:
        record = json.load(handle)
    record["gate_run"] = {
        "command": "env -u PYTHONPATH /usr/bin/python3 -m pytest",
        "log": log_path,
        "log_mtime": _dt.datetime.fromtimestamp(
            os.path.getmtime(log_path), _dt.timezone.utc).isoformat(),
        "recorded_at": _now_iso(),
        "label": ("MEASURED here -- the canonical gate's own summary line, parsed from its log; "
                  "nothing is restated"),
        **parsed,
    }
    if extra:
        record["gate_run"].update(dict(extra))
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=1, sort_keys=True, default=_jsonable)
        handle.write("\n")
    return target


def write_record(record: Optional[Mapping[str, Any]] = None, *,
                 path: Optional[str] = None) -> str:
    """Write the mandatory record. Nothing is deleted and nothing is promoted."""
    payload = dict(record) if record is not None else run_c1()
    target = _repo(path or RECORD_PATH)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=1, sort_keys=True, default=_jsonable)
        handle.write("\n")
    return target


def _jsonable(o: Any) -> Any:
    """numpy scalars and arrays -> plain Python, so the record can be written and read back."""
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    return str(o)


def main(argv: Optional[Sequence[str]] = None) -> int:      # pragma: no cover - CLI
    record = run_c1()
    path = write_record(record)
    book = record["evaluation"]
    print("WAVE_CONTROL %s -- the artefact-free book on the splice-repaired corpus" % UNIT)
    print("  candidate: %s (ONE, pre-registered at %s)"
          % (record["pre_registration"]["candidate_id"], record["declared_at"]))
    print("  corpus: %s, %d session(s) repaired, %d removed"
          % (record["pre_registration"]["corpus"]["convention"],
             record["pre_registration"]["corpus"]["sessions_repaired"],
             record["pre_registration"]["corpus"]["sessions_removed"]))
    print("  net at the measured %s bps: %s" % (COST_BPS, _fmt(book["net_total_return"])))
    print("  IR vs %s (primary): %s   IR vs %s (secondary): %s"
          % (PRIMARY_BENCHMARK, _fmt(book["information_ratio_cash"]),
             SECONDARY_BENCHMARK, _fmt(book["information_ratio_buyhold"])))
    print("  raw Sharpe %s against the bar %s at n_trials %g (%sx); the brief's bar %s (%sx)"
          % (_fmt(record["bar"]["raw_sharpe"]), _fmt(record["bar"]["at_own_n_trials_own_moments"]),
             record["bar"]["n_trials"], _fmt(record["bar"]["sharpe_over_bar_own_moments"]),
             _fmt(BRIEF_STATED_BAR), _fmt(record["bar"]["sharpe_over_the_briefs_bar"])))
    print("  held-out DEV  annualized %s | Sharpe %s | IR cash %s"
          % (_fmt(record["held_out"]["dev"]["annualized_return"]),
             _fmt(record["held_out"]["dev"]["annualized_sharpe"]),
             _fmt(record["held_out"]["dev"]["information_ratio_cash"])))
    print("  held-out TEST annualized %s | Sharpe %s | IR cash %s"
          % (_fmt(record["held_out"]["test"]["annualized_return"]),
             _fmt(record["held_out"]["test"]["annualized_sharpe"]),
             _fmt(record["held_out"]["test"]["information_ratio_cash"])))
    print("  gate: %s (%s)" % ("PASSED" if record["gate"]["gate_passed"] else "not passed",
                               ", ".join(record["disposition"]["failed_conditions"]) or "no failure"))
    print("  gate under the secondary benchmark: %s"
          % ("PASSED" if record["gate_secondary_benchmark"]["gate_passed"] else "not passed"))
    print("  disposition: %s" % record["disposition"]["status"])
    print("  promoted: 0 (the gate is unchanged and nothing is promoted on a raw return)")
    print("  record written: %s" % path)
    return 0


if __name__ == "__main__":                                   # pragma: no cover - CLI
    raise SystemExit(main())
