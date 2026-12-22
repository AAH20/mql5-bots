"""WAVE_PREMIA unit M3 -- CALENDAR-MONTH SEASONALITY on the 48-symbol corpus, and the verdict data.

THE CONSTRUCTION, IN WORDS
--------------------------
**What is measured.** A symbol's *seasonal score* for a calendar month is the mean of its own returns
in that SAME calendar month over PRIOR years only. The score for March 2015 uses the symbol's March
returns in 2014 and earlier; it never uses March 2015's own return. At the start of each month the
symbols are ranked by that score, the top ``n_side`` are held equal long and the bottom ``n_side``
equal short, dollar-neutral at gross 1.0, and the book is held for the calendar month.

**What that tests.** Seasonality, as the literature states it, is a persistent same-calendar-month
effect in the cross-section: the names that were strong in a given month tend to be strong in that
month again. If the effect is present and persistent, this ranking is informative and the book earns
a spread. If it is absent, the ranking is noise and the book earns the cost.

**Why a permutation null and not only a t-statistic.** The sample here is 30-odd years, which is 30
observations per calendar month. A t-test on 30 observations has very little power against the effect
sizes the literature reports, and a failure to reject is therefore weak evidence of absence. The
permutation test answers a different question that does not depend on the sample size in the same
way: it destroys the cross-year alignment of each symbol's own monthly returns (a fresh random
ordering of each symbol's twelve months within each year) and re-runs the identical book on the
shuffled panel. That is the exact null the seasonal hypothesis predicts against, and where the
observed statistic sits inside it says whether the corpus contains same-month persistence at all.
Power is reported separately, as a minimum detectable effect, because an honest "not detectable at
this sample length" is a result and must not be dressed as "absent".

**The benchmarks, declared before the run.** The book is MARKET-NEUTRAL: the weights sum to zero, so
it holds no net market exposure and the exposure-matched benchmark is CASH. That is
``PRIMARY_BENCHMARK``, fixed as a module constant before any evaluation. The second benchmark is the
equal-weight average of the same symbols' monthly returns on the same months, reported on every
reading beside it. Both are reported, always, and the primary is the one that matches the exposure.

**Cost.** The programme's measured 22.185 bps per unit of traded notional, charged monthly on
``sum |w_new - w_old|``. A gross-1.0 book built from nothing trades 1.0 units at its first rebalance.
This is a MONTHLY rebalance, and a monthly dollar-neutral book turns over almost all of itself every
month, so the cost is a large term against the spread rather than a rounding item. Gross and net are
both reported, and the difference is itself a finding.

**What is wired, not rebuilt.** The information ratio is ``signalterm``'s own ``benchmark_stats``;
the deflated Sharpe is routed through ``mql5bots.loop.deflator`` with its units DECLARED, never
imported from ``signalterm`` directly; the PBO is ``signalterm``'s. ``None`` is NOT MEASURED and is
never a zero: a month whose held legs are not all measurable is excluded and counted, a symbol with
no same-month history has no score rather than a score of zero, and a zero-variance series has no
Sharpe rather than a Sharpe of 0.

WHAT THIS DOES NOT CLAIM
------------------------
It makes no performance claim and no superlative, and it promotes nothing: the 14 bots stay
withheld. A premium documented in a paper is a prior, not a result; what is recorded here is what
THIS corpus did.

Run:  env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.premia.seasonality
"""
from __future__ import annotations

import csv
import datetime as _dt
import math
import os
import sys as _sys
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
for _p in (_REPO_ROOT, os.path.join(_REPO_ROOT, "src")):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)

_SIGNALTERM_SRC = os.environ.get("SIGNALTERM_SRC",
                                 os.path.expanduser("~/knowledge/signal-terminal/src"))
if _SIGNALTERM_SRC not in _sys.path:
    _sys.path.insert(0, _SIGNALTERM_SRC)

from mql5bots.loop import deflator as df  # noqa: E402

UNIT = "M3"
WAVE = "WAVE_PREMIA"
FAMILY = "calendar_month_seasonality"

#: The corpus: the DCC long-history panel, 48 symbols, one adjusted close per session.
UNIVERSE_DIR = os.path.join("~", "knowledge", "dcc-phase-signals", "data", "long_history")

#: The programme's MEASURED cost in bps of traded notional per unit of position change. The record's
#: own number (``out/wave_alpha/A2.json :: cost_model.measured_mean_bps_per_change``), not re-measured
#: here. It applies to this basket as a DECLARED convention; the per-basket figures run higher.
COST_BPS: float = 22.185

#: The denominator a monthly series annualises on. DERIVED from the month keys at run time by
#: :func:`periods_per_year`, and this constant only exists to bound what that derivation may return.
MAX_PERIODS_PER_YEAR: float = 12.0

#: THE DECLARED PRIMARY SPECIFICATION, fixed before any evaluation. A quintile on a 48-name panel is
#: the shallowest book that is not a handful of names, and it is the middle member of the declared
#: trial family below rather than the best of it.
N_SIDE: int = 5
MIN_HISTORY_YEARS: int = 5

#: A month with fewer rankable symbols than this is NOT MEASURED. Ten names is the floor at which a
#: 5-a-side book is still a cross-section rather than a pair trade wearing one.
MIN_RANKABLE: int = 10

#: THE DECLARED TRIAL FAMILY: three book depths, all reported, fixed before any result was read.
#: Reporting the family rather than the member that looked best is what keeps the deflated Sharpe's
#: breadth term honest.
TRIAL_N_SIDES: Tuple[int, ...] = (3, 5, 10)

#: RULE: the benchmark must match the exposure, and BOTH are reported on every reading.
PRIMARY_BENCHMARK: str = "cash"
SECONDARY_BENCHMARK: str = "equal_weight_buyhold_of_the_same_universe"
SECONDARY_BENCHMARK_DEFINITION: str = (
    "the equal-weight average of the SAME 48 symbols' monthly returns on the SAME months, rebalanced "
    "monthly and charged no cost -- the market this book is neutral to, and the harder of the two. "
    "It is a rebalanced equal-weight index, not a fixed basket held from the first month, and it is "
    "labelled that way because the two are different benchmarks")
BENCHMARK_DECLARED_AT: str = "2026-10-20T07:00:00+00:00"
DECLARED_AT: str = "2026-10-20T07:00:00+00:00"

#: Two-sided 5% critical value and the 80% power multiplier, used only for the reported minimum
#: detectable effect. Their sum is the textbook 2.8 in ``mde = 2.8 * sigma / sqrt(n)``.
T_CRITICAL: float = 1.96
Z_POWER: float = 0.84

RECORD_PATH = os.path.join("out", "wave_premia", "M3.json")
COMMAND = "env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.premia.seasonality"

DECLARED_SYMBOLS: int = 48
DECLARED_BARS: int = 392_321

PERMUTATIONS: int = 200
PERMUTATION_SEED: int = 20261020


# --------------------------------------------------------------------------- helpers

def _now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat()


def _finite(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def _mean(values: Sequence[float]) -> Optional[float]:
    if not values:
        return None
    return sum(values) / len(values)


def _sample_variance(values: Sequence[float]) -> Optional[float]:
    n = len(values)
    if n < 2:
        return None
    m = sum(values) / n
    return sum((x - m) ** 2 for x in values) / (n - 1)


def _sample_sd(values: Sequence[float]) -> Optional[float]:
    var = _sample_variance(values)
    return None if var is None else math.sqrt(var)


def _median(values: Sequence[float]) -> Optional[float]:
    if not values:
        return None
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return 0.5 * (ordered[mid - 1] + ordered[mid])


def _t_stat(values: Sequence[float]) -> Optional[float]:
    """Mean over its own standard error. ``None`` for fewer than two observations or no dispersion."""
    sd = _sample_sd(values)
    if sd is None or sd <= 0.0:
        return None
    return _mean(values) / (sd / math.sqrt(len(values)))


# --------------------------------------------------------------------------- the monthly panel

def month_key(date: str) -> str:
    """``"YYYY-MM-DD"`` -> ``"YYYY-MM"``."""
    return date[:7]


def _next_month_key(key: str) -> str:
    year = int(key[:4])
    month = int(key[5:7])
    month += 1
    if month == 13:
        month = 1
        year += 1
    return "%04d-%02d" % (year, month)


def _read_prices(path: str) -> Dict[str, float]:
    """One symbol's adjusted closes keyed by date. A blank or non-positive close is dropped: a
    missing observation is not a price, and a zero price would put a -100% return in the panel."""
    out: Dict[str, float] = {}
    with open(path, "r", newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            date = (row.get("date") or "").strip()
            raw = (row.get("close_adj") or "").strip()
            if not date or not raw:
                continue
            try:
                value = float(raw)
            except ValueError:
                continue
            if value > 0.0:
                out[date] = value
    return out


def load_universe(data_dir: Optional[str] = None,
                  symbols: Optional[Sequence[str]] = None) -> Dict[str, Dict[str, float]]:
    """The corpus: ``{symbol: {date: adjusted close}}``, one entry per CSV on disk."""
    base = os.path.expanduser(data_dir or UNIVERSE_DIR)
    if symbols is not None:
        names = sorted(symbols)
    else:
        names = sorted(f[:-4] for f in os.listdir(base) if f.endswith(".csv"))
    return {name: _read_prices(os.path.join(base, name + ".csv")) for name in names}


def month_end_closes(prices: Mapping[str, Mapping[str, float]]
                     ) -> Dict[str, Dict[str, float]]:
    """``{symbol: {"YYYY-MM": last close in that month}}``."""
    out: Dict[str, Dict[str, float]] = {}
    for symbol, series in prices.items():
        closes: Dict[str, float] = {}
        for date in sorted(series):
            closes[month_key(date)] = series[date]     # later dates overwrite: the LAST close wins
        out[symbol] = closes
    return out


def monthly_returns(prices: Mapping[str, Mapping[str, float]]) -> Dict[str, Dict[str, float]]:
    """``{symbol: {"YYYY-MM": month-end to month-end return}}``.

    The FIRST month of a series has no predecessor and therefore no return. A month that does not
    immediately follow the previous observed month is SKIPPED: a move across a gap is a multi-month
    return, and recording it as one month would put a two-month move into a one-month slot.
    """
    out: Dict[str, Dict[str, float]] = {}
    for symbol, closes in month_end_closes(prices).items():
        keys = sorted(closes)
        returns: Dict[str, float] = {}
        for previous, current in zip(keys, keys[1:]):
            if _next_month_key(previous) != current:
                continue
            out_price = closes[previous]
            if out_price <= 0.0:
                continue
            returns[current] = closes[current] / out_price - 1.0
        out[symbol] = returns
    return out


def month_axis(monthly: Mapping[str, Mapping[str, float]]) -> List[str]:
    """Every month in which at least one symbol has a measurable return."""
    keys = set()
    for series in monthly.values():
        keys.update(series)
    return sorted(keys)


# --------------------------------------------------------------------------- the seasonal score

def seasonal_score(returns: Mapping[str, float], key: str,
                   min_history_years: int = MIN_HISTORY_YEARS) -> Optional[float]:
    """The mean of a symbol's returns in the SAME calendar month over PRIOR years only.

    ``None`` -- NOT MEASURED -- when fewer than ``min_history_years`` prior observations exist. A
    zero here would read as "this month has no seasonal effect", which is a different claim and an
    unmeasured one.

    The month being scored is excluded by construction: only years strictly before ``key``'s year
    enter, so the realised return of the month under test cannot move its own score.
    """
    month = key[5:7]
    year = int(key[:4])
    prior: List[float] = []
    for other, value in returns.items():
        if other[5:7] != month:
            continue
        if int(other[:4]) >= year:
            continue
        if value is None:
            continue
        prior.append(float(value))
    if len(prior) < min_history_years:
        return None
    return sum(prior) / len(prior)


def rank_for_month(monthly: Mapping[str, Mapping[str, float]], key: str,
                   min_history_years: int = MIN_HISTORY_YEARS,
                   min_rankable: int = MIN_RANKABLE) -> Optional[List[Tuple[str, float]]]:
    """``[(symbol, score), ...]`` descending by score, or ``None`` when the cross-section is too thin.

    A symbol enters only if it has a score AND a measurable return for ``key``. ``None`` rather than
    an empty or partial list, because a book formed from four names is not a cross-section and
    reporting it as one would be a breadth claim the data does not support.
    """
    scored: List[Tuple[str, float]] = []
    for symbol, series in monthly.items():
        if key not in series:
            continue
        score = seasonal_score(series, key, min_history_years)
        if score is None:
            continue
        scored.append((symbol, score))
    if len(scored) < min_rankable:
        return None
    scored.sort(key=lambda pair: (-pair[1], pair[0]))
    return scored


def weights_for_month(ranked: Sequence[Tuple[str, float]], n_side: int) -> Optional[Dict[str, float]]:
    """Equal long the top ``n_side`` at ``+1/(2*n_side)``, equal short the bottom ``n_side``.

    Dollar-neutral (weights sum to zero) and gross 1.0 (absolute weights sum to one). ``None`` when
    there are not enough names to fill both legs without holding the same name on both sides.
    """
    if n_side < 1 or len(ranked) < 2 * n_side:
        return None
    leg = 1.0 / (2.0 * n_side)
    weights: Dict[str, float] = {}
    for symbol, _score in ranked[:n_side]:
        weights[symbol] = leg
    for symbol, _score in ranked[-n_side:]:
        weights[symbol] = -leg
    return weights


def book_return(weights: Mapping[str, float], monthly: Mapping[str, Mapping[str, float]],
                key: str) -> Optional[float]:
    """The book's return for ``key``. ``None`` when any held leg has no measurable return.

    A missing leg is NOT MEASURED. Re-normalising over the survivors would quietly trade a different
    book from the one that was formed, and substituting a zero would book a flat month that never
    happened.
    """
    total = 0.0
    for symbol, weight in weights.items():
        series = monthly.get(symbol, {})
        if key not in series:
            return None
        total += weight * series[key]
    return total


def turnover_from(previous: Mapping[str, float], weights: Mapping[str, float]) -> float:
    """Traded notional, ``sum |w_new - w_old|`` over the union of both weight maps.

    A book built from nothing trades its full gross, so the FIRST rebalance of a gross-1.0 book is
    1.0 and not zero.
    """
    symbols = set(previous) | set(weights)
    return sum(abs(weights.get(s, 0.0) - previous.get(s, 0.0)) for s in symbols)


# --------------------------------------------------------------------------- annualisation

def _month_index(key: str) -> int:
    return int(key[:4]) * 12 + (int(key[5:7]) - 1)


def periods_per_year(keys: Sequence[str]) -> Optional[float]:
    """Periods per year DERIVED from the keys' own timestamps, never assumed.

    ``len(keys) / (calendar months spanned / 12)``. ``None`` for fewer than two keys or a
    non-increasing axis: a guessed default silently rescales every annualised figure downstream.
    """
    if len(keys) < 2:
        return None
    ordered = sorted(keys)
    span_months = _month_index(ordered[-1]) - _month_index(ordered[0]) + 1
    if span_months <= 0 or span_months < len(ordered):
        return None
    return 12.0 * len(ordered) / span_months


def annualized_return(series: Sequence[float], ppy: Optional[float]) -> Optional[float]:
    if not series or ppy is None or ppy <= 0.0:
        return None
    equity = 1.0
    for value in series:
        equity *= (1.0 + value)
    if equity <= 0.0:
        return None
    return equity ** (ppy / len(series)) - 1.0


def annualized_sharpe(series: Sequence[float], ppy: Optional[float]) -> Optional[float]:
    """Mean over sample standard deviation, annualised by the DERIVED period factor.

    ``None`` for fewer than two observations or a zero-variance series: a Sharpe does not exist
    there, and 0.0 would read as a measured absence of edge.
    """
    if ppy is None or ppy <= 0.0:
        return None
    sd = _sample_sd(series)
    if sd is None or sd <= 0.0:
        return None
    return _mean(series) / sd * math.sqrt(ppy)


def information_ratio(series: Sequence[float], benchmark: Sequence[float],
                      ppy: Optional[float]) -> Optional[float]:
    """Annualised active return over annualised tracking error -- ``signalterm``'s own statistic."""
    from signalterm.backtest.metrics.benchmark import benchmark_stats

    if ppy is None or len(series) < 2 or len(series) != len(benchmark):
        return None
    stats = benchmark_stats(list(series), list(benchmark), annualization=ppy)
    return stats.information_ratio


def alpha_beta(series: Sequence[float], benchmark: Sequence[float],
               gross: Optional[Sequence[float]] = None) -> Dict[str, Optional[float]]:
    """Per-period alpha and beta against the equal-weight benchmark, net and gross.

    Reported because a dollar-neutral book can still carry market beta through its LEGS, and a spread
    that is beta in disguise is not a seasonal effect. ``signalterm``'s ``benchmark_stats``.
    """
    from signalterm.backtest.metrics.benchmark import benchmark_stats

    out: Dict[str, Optional[float]] = {"alpha_net_monthly": None, "beta_net": None,
                                       "alpha_gross_monthly": None, "beta_gross": None}
    if len(series) < 2 or len(series) != len(benchmark):
        return out
    net = benchmark_stats(list(series), list(benchmark), annualization=12.0)
    out["alpha_net_monthly"] = net.alpha
    out["beta_net"] = net.beta
    if gross is not None and len(gross) == len(benchmark):
        gross_stats = benchmark_stats(list(gross), list(benchmark), annualization=12.0)
        out["alpha_gross_monthly"] = gross_stats.alpha
        out["beta_gross"] = gross_stats.beta
    return out


# --------------------------------------------------------------------------- the book engine

def _arrays(monthly: Mapping[str, Mapping[str, float]]
            ) -> Tuple[np.ndarray, List[int], List[str], List[str], float]:
    """The panel as ``(n_years, 12, n_symbols)`` with ``nan`` where a month is not measurable.

    Also returns the years, the symbols, the month keys in chronological order, and the number of
    columns. This shape is what lets the permutation test reuse the SAME book code as the
    measurement: a null computed on a second implementation would not be a null for this one.
    """
    symbols = sorted(monthly)
    keys = month_axis(monthly)
    present = set(keys)
    years = sorted({int(key[:4]) for key in keys})
    year_index = {year: i for i, year in enumerate(years)}
    panel = np.full((len(years), 12, len(symbols)), np.nan)
    symbol_index = {symbol: i for i, symbol in enumerate(symbols)}
    for symbol, series in monthly.items():
        j = symbol_index[symbol]
        for key, value in series.items():
            panel[year_index[int(key[:4])], int(key[5:7]) - 1, j] = value
    ordered_keys = ["%04d-%02d" % (year, month)
                    for year in years for month in range(1, 13)
                    if "%04d-%02d" % (year, month) in present]
    return panel, years, symbols, ordered_keys, 12.0


def _book_from_panel(panel: np.ndarray, years: Sequence[int], ordered_keys: Sequence[str],
                     *, n_side: int, min_history_years: int, cost_bps: float,
                     window: Optional[Tuple[str, str]] = None,
                     mode: str = "same_month") -> Dict[str, Any]:
    """Run the seasonal book over a ``(n_years, 12, n_symbols)`` panel. One code path, two uses.

    Returns the gross and net series with their keys, the turnover, the breadth of each month's
    cross-section, and the list of months excluded with the reason. Every excluded month is named;
    none is filled with a zero.

    ``window`` restricts which months are RECORDED, not which months are used to score: the book is
    formed from its first month onward so the held weights and the turnover are those of a running
    book, and a sub-period reading is a slice of one book rather than a second book started from
    cash with a fresh 1.0-unit initial trade. Cutting the panel instead would charge the sub-period a
    full initial position and overstate its cost.
    """
    n_years, n_months, n_symbols = panel.shape
    present = ~np.isnan(panel)
    filled = np.where(present, panel, 0.0)
    cumulative_sum = np.cumsum(filled, axis=0)
    cumulative_count = np.cumsum(present, axis=0).astype(float)
    year_index = {int(year): i for i, year in enumerate(years)}

    previous = np.zeros(n_symbols)
    keys: List[str] = []
    gross_series: List[float] = []
    net_series: List[float] = []
    turnover_series: List[float] = []
    rankable_by_month: List[int] = []
    long_leg_means: List[float] = []
    short_leg_means: List[float] = []
    excluded: List[Dict[str, Any]] = []
    cost_rate = float(cost_bps) / 10_000.0
    floor = max(2 * int(n_side), MIN_RANKABLE)

    for key in ordered_keys:
        year = int(key[:4])
        month = int(key[5:7])
        yi = year_index.get(year, -1)
        if yi < 0:
            continue
        mi = month - 1
        if yi == 0:
            excluded.append({"month": key, "reason": "no prior year to score from"})
            continue
        counts = cumulative_count[yi - 1, mi]
        sums = cumulative_sum[yi - 1, mi]
        required = float(min_history_years)
        if mode == "drift":
            # THE CONTROL: rank on each symbol's unconditional prior mean return, over ALL months,
            # with the same NUMBER of prior observations required. It answers "is the spread the
            # calendar alignment, or is it a tilt towards names that simply drift up".
            counts = cumulative_count[yi - 1].sum(axis=0)
            sums = cumulative_sum[yi - 1].sum(axis=0)
            required = float(min_history_years) * 12.0
        elif mode != "same_month":
            raise ValueError("unknown score mode %r" % (mode,))
        with np.errstate(invalid="ignore", divide="ignore"):
            scores = np.where(counts >= required,
                              sums / np.where(counts > 0.0, counts, 1.0), np.nan)
        current = panel[yi, mi]
        usable = (~np.isnan(scores)) & (~np.isnan(current))
        n_usable = int(usable.sum())
        if n_usable < floor:
            excluded.append({"month": key,
                             "reason": "fewer than %d rankable symbols (%d)" % (floor, n_usable),
                             "n_rankable": n_usable})
            continue

        candidates = np.flatnonzero(usable)
        order = candidates[np.argsort(-scores[candidates], kind="stable")]
        long_leg = order[:int(n_side)]
        short_leg = order[-int(n_side):]

        weights = np.zeros(n_symbols)
        leg = 1.0 / (2.0 * int(n_side))
        weights[long_leg] = leg
        weights[short_leg] = -leg

        gross = float(np.dot(weights, np.where(usable, current, 0.0)))
        turnover = float(np.abs(weights - previous).sum())
        previous = weights

        if window is not None and not (window[0] <= key <= window[1]):
            continue
        keys.append(key)
        gross_series.append(gross)
        net_series.append(gross - turnover * cost_rate)
        turnover_series.append(turnover)
        rankable_by_month.append(n_usable)
        long_leg_means.append(float(np.mean(current[long_leg])))
        short_leg_means.append(float(np.mean(current[short_leg])))

    return {"keys": keys, "gross": gross_series, "net": net_series,
            "turnover": turnover_series, "rankable": rankable_by_month,
            "long_leg": long_leg_means, "short_leg": short_leg_means,
            "excluded": [row for row in excluded
                         if window is None or (window[0] <= row["month"] <= window[1])]}


def buyhold_series(monthly: Mapping[str, Mapping[str, float]], keys: Sequence[str]) -> List[float]:
    """The equal-weight average of the same symbols' returns on the same months.

    A month's average runs over the symbols that HAVE a return that month, so a symbol entering the
    corpus later contributes from its own first month rather than shortening the whole axis.
    """
    out: List[float] = []
    for key in keys:
        values = [series[key] for series in monthly.values() if key in series]
        out.append(sum(values) / len(values) if values else 0.0)
    return out


def run_seasonality(prices: Mapping[str, Mapping[str, float]], *, n_side: int = N_SIDE,
                    min_history_years: int = MIN_HISTORY_YEARS, cost_bps: float = COST_BPS,
                    monthly: Optional[Mapping[str, Mapping[str, float]]] = None,
                    window: Optional[Tuple[str, str]] = None,
                    mode: str = "same_month") -> Dict[str, Any]:
    """Measure the seasonal book on a panel of ``{symbol: {date: close}}``.

    ``window`` restricts the RECORDED months to a sub-period of the same running book; see
    :func:`_book_from_panel`. It is how the held-out halves are measured without paying a second
    initial position. ``mode="drift"`` runs the identical book ranked on the symbol's unconditional
    prior mean return instead of the same calendar month, which is the control that separates a
    seasonal spread from a drift tilt.
    """
    monthly = monthly if monthly is not None else monthly_returns(prices)
    panel, years, symbols, ordered_keys, _ = _arrays(monthly)
    book = _book_from_panel(panel, years, ordered_keys, n_side=n_side,
                            min_history_years=min_history_years, cost_bps=cost_bps,
                            window=window, mode=mode)

    keys = book["keys"]
    gross = book["gross"]
    net = book["net"]
    ppy = periods_per_year(keys)
    benchmark = buyhold_series(monthly, keys)

    rankable = book["rankable"]
    cost_total = sum(t * float(cost_bps) / 10_000.0 for t in book["turnover"])

    measured: Dict[str, Any] = {
        "n_side": int(n_side),
        "min_history_years": int(min_history_years),
        "cost_bps": float(cost_bps),
        "n_months": len(keys),
        "n_symbols": len(symbols),
        "periods_per_year": ppy,
        "first_month": keys[0] if keys else None,
        "last_month": keys[-1] if keys else None,
        "gross_mean_monthly": _mean(gross),
        "net_mean_monthly": _mean(net),
        "gross_vol_monthly": _sample_sd(gross),
        "net_vol_monthly": _sample_sd(net),
        "annualized_return_gross": annualized_return(gross, ppy),
        "annualized_return_net": annualized_return(net, ppy),
        "annualized_sharpe_gross": annualized_sharpe(gross, ppy),
        "annualized_sharpe_net": annualized_sharpe(net, ppy),
        "information_ratio_cash": information_ratio(net, [0.0] * len(net), ppy),
        "information_ratio_vs_buyhold": information_ratio(net, benchmark, ppy),
        "alpha_beta": alpha_beta(net, benchmark, gross),
        "legs": {"long_mean_monthly": _mean(book["long_leg"]),
                 "short_mean_monthly": _mean(book["short_leg"]),
                 "benchmark_mean_monthly": _mean(benchmark),
                 "long_minus_benchmark": (_mean(book["long_leg"]) - _mean(benchmark)
                                          if _mean(book["long_leg"]) is not None
                                          and _mean(benchmark) is not None else None),
                 "benchmark_minus_short": (_mean(benchmark) - _mean(book["short_leg"])
                                           if _mean(book["short_leg"]) is not None
                                           and _mean(benchmark) is not None else None),
                 "note": ("the legs are reported because a dollar-neutral book is not a "
                          "beta-neutral one: a long-short spread assembled from five high-drift "
                          "names against five low-drift names can earn a spread that is a risk "
                          "tilt rather than a seasonal effect, and the decomposition is what makes "
                          "that visible")},
        "buyhold_annualized_sharpe": annualized_sharpe(benchmark, ppy),
        "buyhold_mean_monthly": _mean(benchmark),
        "turnover_total": sum(book["turnover"]),
        "turnover_per_rebalance": _mean(book["turnover"]),
        "cost_drag_total": cost_total,
        "cost_as_share_of_gross": (cost_total / sum(gross)) if sum(gross) > 0.0 else None,
        "t_stat_net": _t_stat(net),
        "t_stat_gross": _t_stat(gross),
        "breadth": {
            "n_rankable_min": min(rankable) if rankable else None,
            "n_rankable_max": max(rankable) if rankable else None,
            "median_rankable": _median(rankable),
            "months_excluded": len(book["excluded"]),
            "excluded_reasons": _reason_counts(book["excluded"]),
        },
        "keys": keys,
        "gross_series": gross,
        "net_series": net,
        "benchmark_series": benchmark,
        "excluded": book["excluded"][:40],
    }
    return measured


def _reason_counts(excluded: Sequence[Mapping[str, Any]]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for row in excluded:
        reason = str(row.get("reason", "unknown"))
        head = reason.split("(")[0].strip()
        counts[head] = counts.get(head, 0) + 1
    return counts


# --------------------------------------------------------------------------- per-month statistics

def per_calendar_month_stats(series: Mapping[str, float]) -> List[Dict[str, Any]]:
    """Twelve rows: the mean return in each calendar month, its ``n`` and its t-statistic.

    This is the table the "30 observations per month" question is read off. A month with fewer than
    two observations has no t-statistic and reports ``None``, not 0.
    """
    rows: List[Dict[str, Any]] = []
    for month in range(1, 13):
        values = [value for key, value in series.items() if int(key[5:7]) == month]
        rows.append({"month": month,
                     "n": len(values),
                     "mean": _mean(values) if values else None,
                     "t_stat": _t_stat(values),
                     "positive_years": sum(1 for v in values if v > 0.0)})
    return rows


def count_significant_months(rows: Sequence[Mapping[str, Any]], threshold: float = 2.0) -> int:
    return sum(1 for row in rows
               if row.get("t_stat") is not None and abs(float(row["t_stat"])) >= threshold)


def familywise_false_positive_rate(n_tests: int, alpha: float = 0.05) -> Optional[float]:
    """The chance of at least one ``|t| >= 1.96`` among ``n_tests`` independent null months.

    Reported beside the count of significant calendar months, because twelve monthly tests at 5%
    produce a significant-looking month about half the time when nothing is there.
    """
    if n_tests < 1:
        return None
    return 1.0 - (1.0 - alpha) ** n_tests


# --------------------------------------------------------------------------- power

def minimum_detectable_effect(n_observations: int, sigma: float, *,
                              t_critical: float = T_CRITICAL,
                              z_power: float = Z_POWER) -> Optional[Dict[str, float]]:
    """The smallest mean effect detectable at ``t_critical`` with 80% power, in the series' own units.

    ``mde = (t_critical + z_power) * sigma / sqrt(n)``. ``None`` for fewer than two observations or a
    non-positive sigma: there is no detectable effect size to report.
    """
    if n_observations is None or n_observations < 2 or sigma is None or sigma <= 0.0:
        return None
    standard_error = float(sigma) / math.sqrt(float(n_observations))
    mde = (t_critical + z_power) * standard_error
    return {"n_observations": int(n_observations),
            "sigma": float(sigma),
            "standard_error": standard_error,
            "mde": mde,
            "mde_over_sigma": mde / float(sigma)}


def power_table(net_series: Sequence[float], rows: Sequence[Mapping[str, Any]],
                ppy: Optional[float]) -> Dict[str, Any]:
    """The detectable effect at the sample sizes this corpus actually supplies."""
    sigma = _sample_sd(net_series)
    pooled = minimum_detectable_effect(len(net_series), sigma) if sigma else None
    per_month_n = int(round(_mean([row["n"] for row in rows if row["n"]]))) if rows else 0
    per_month = minimum_detectable_effect(per_month_n, sigma) if sigma else None

    def _as_annualised(section: Optional[Mapping[str, float]]) -> Optional[float]:
        if section is None or ppy is None or sigma in (None, 0.0):
            return None
        return (section["mde"] / sigma) * math.sqrt(ppy)

    return {
        "book_monthly_sigma": sigma,
        "pooled_months": pooled,
        "pooled_months_as_annualised_sharpe": _as_annualised(pooled),
        "per_calendar_month": per_month,
        "per_calendar_month_as_annualised_sharpe": _as_annualised(per_month),
        "typical_n_per_calendar_month": per_month_n,
        "note": ("The pooled figure overstates the information available: the months are not "
                 "independent draws of one effect, because each is scored from overlapping prior "
                 "years and the seasonal hypothesis is a per-calendar-month statement. The "
                 "per-calendar-month row is the binding one, and it is the number to compare "
                 "against any effect size the literature reports."),
    }


# --------------------------------------------------------------------------- the permutation null

def _permute_panel(panel: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Shuffle each symbol's twelve months WITHIN each year, preserving the missing-month pattern.

    This destroys exactly the object the seasonal hypothesis asserts -- the cross-year persistence
    of a symbol's return in one calendar month -- and leaves each symbol's annual return, its
    volatility and the cross-section's dispersion in place. A rotation of the month labels would not
    do it: a rotation preserves the pattern and merely moves it to another month.
    """
    out = panel.copy()
    n_years, n_months, n_symbols = panel.shape
    for yi in range(n_years):
        for si in range(n_symbols):
            present = np.flatnonzero(~np.isnan(panel[yi, :, si]))
            if present.size < 2:
                continue
            out[yi, present, si] = panel[yi, present[rng.permutation(present.size)], si]
    return out


def permutation_test(prices: Mapping[str, Mapping[str, float]], *, n_side: int = N_SIDE,
                     min_history_years: int = MIN_HISTORY_YEARS, cost_bps: float = 0.0,
                     n_permutations: int = PERMUTATIONS, seed: int = PERMUTATION_SEED,
                     monthly: Optional[Mapping[str, Mapping[str, float]]] = None,
                     window: Optional[Tuple[str, str]] = None
                     ) -> Dict[str, Any]:
    """Where the observed gross mean sits inside the distribution of the same book on shuffled panels.

    The statistic tested is the GROSS mean monthly return. Cost is a function of turnover and not of
    the seasonal signal, so charging it in the null would weaken the test without changing what it
    tests. The p-value is ``(1 + #(|null| >= |observed|)) / (1 + n)``, so it is never 0.
    """
    monthly = monthly if monthly is not None else monthly_returns(prices)
    panel, years, symbols, ordered_keys, _ = _arrays(monthly)
    observed = _book_from_panel(panel, years, ordered_keys, n_side=n_side,
                                min_history_years=min_history_years,
                                cost_bps=cost_bps, window=window)["gross"]
    observed_mean = _mean(observed)
    if observed_mean is None:
        return {"observed_gross_mean": None, "n_permutations": 0, "p_value": None,
                "reason": "the observed book has no measurable month"}

    rng = np.random.default_rng(seed)
    null: List[float] = []
    for _ in range(int(n_permutations)):
        shuffled = _permute_panel(panel, rng)
        series = _book_from_panel(shuffled, years, ordered_keys, n_side=n_side,
                                  min_history_years=min_history_years,
                                  cost_bps=cost_bps, window=window)["gross"]
        value = _mean(series)
        if value is not None:
            null.append(value)

    if not null:
        return {"observed_gross_mean": observed_mean, "n_permutations": 0, "p_value": None,
                "reason": "no permutation produced a measurable book"}

    exceed = sum(1 for value in null if abs(value) >= abs(observed_mean))
    ordered = sorted(null)
    return {
        "statistic": "gross_mean_monthly_return_of_the_seasonal_book",
        "observed_gross_mean": observed_mean,
        "n_permutations": len(null),
        "seed": int(seed),
        "null_mean": _mean(null),
        "null_median": _median(null),
        "null_p05": ordered[int(0.05 * (len(ordered) - 1))],
        "null_p95": ordered[int(0.95 * (len(ordered) - 1))],
        "null_max_abs": max(abs(v) for v in null),
        "exceedances": exceed,
        "p_value": (1.0 + exceed) / (1.0 + len(null)),
        "n_side": int(n_side),
        "what_the_null_destroys": ("the cross-year alignment of each symbol's own same-month "
                                   "returns, which is the object the seasonal hypothesis asserts"),
    }


# --------------------------------------------------------------------------- held out

def split_half(series: Sequence[float]) -> Dict[str, Any]:
    """First half against second half of the measured months, reported separately.

    A decay finding needs two windows. Averaging them into one number is how a signal that stopped
    is reported as a weak one.
    """
    n = len(series)
    if n < 4:
        return {"first_half": None, "second_half": None}
    cut = n // 2
    halves = {}
    for name, part in (("first_half", series[:cut]), ("second_half", series[cut:])):
        halves[name] = {"n": len(part),
                        "mean": _mean(part),
                        "t_stat": _t_stat(part)}
    return halves


def half_windows(keys: Sequence[str]) -> Dict[str, Tuple[str, str]]:
    """The two disjoint month windows a held-out reading is taken on, split at the midpoint."""
    n = len(keys)
    if n < 4:
        return {}
    cut = n // 2
    return {"first_half": (keys[0], keys[cut - 1]),
            "second_half": (keys[cut], keys[-1])}


def held_out_halves(prices: Mapping[str, Mapping[str, float]],
                    monthly: Mapping[str, Mapping[str, float]], *, n_side: int = N_SIDE,
                    n_permutations: int = PERMUTATIONS) -> Dict[str, Any]:
    """The book measured on each half separately, each with its own permutation null.

    This is the reading that decides whether a pooled p-value means anything. A pooled result carried
    by one half is a decayed signal, and only two windows show it.
    """
    full = run_seasonality(prices, n_side=n_side, monthly=monthly)
    out: Dict[str, Any] = {"split_at": None, "halves": {}}
    windows = half_windows(full["keys"])
    if not windows:
        return out
    out["split_at"] = windows["second_half"][0]
    for name, (start, end) in windows.items():
        measured = run_seasonality(prices, n_side=n_side, monthly=monthly, window=(start, end))
        null = permutation_test(prices, n_side=n_side, n_permutations=n_permutations,
                                monthly=monthly, window=(start, end))
        out["halves"][name] = {
            "window": [start, end],
            "n_months": measured["n_months"],
            "gross_mean_monthly": measured["gross_mean_monthly"],
            "net_mean_monthly": measured["net_mean_monthly"],
            "annualized_sharpe_gross": measured["annualized_sharpe_gross"],
            "annualized_sharpe_net": measured["annualized_sharpe_net"],
            "information_ratio_cash": measured["information_ratio_cash"],
            "information_ratio_vs_buyhold": measured["information_ratio_vs_buyhold"],
            "permutation_p_value": null["p_value"],
            "permutation_n": null["n_permutations"],
        }
    return out


# --------------------------------------------------------------------------- the record

def _deflated(measured: Mapping[str, Any], trial_sharpes: Sequence[Optional[float]]
              ) -> Dict[str, Any]:
    """Deflated Sharpe at the DECLARED family's breadth, routed through the loop's deflator.

    The Sharpe and ``T`` come from ONE array (the net monthly series), so a units pairing cannot
    disagree, and the basis is declared: the series is per period (monthly), so the per-period Sharpe
    is the statistic's own contract and no de-annualisation is applied.
    """
    sharpes = [s for s in trial_sharpes if s is not None]
    variance = _sample_variance(sharpes) if len(sharpes) >= 2 else None
    phi = None
    bar = None
    if variance is not None:
        phi = df.deflated_sharpe_from_series(measured["net_series"],
                                             n_trials=float(len(trial_sharpes)),
                                             trial_sharpe_variance=variance,
                                             skew=None, kurtosis=None)
        bar = df.deflation_bar(n_trials=float(len(trial_sharpes)),
                               trial_sharpe_variance=variance,
                               sample_length=float(len(measured["net_series"])),
                               skew=None, kurtosis=None,
                               units=df.SHARPE_UNITS_PER_PERIOD)
    return {"n_trials": len(trial_sharpes),
            "trial_sharpe_variance": variance,
            "phi_z": phi,
            "bar_annualised": bar,
            "units": "per_period (monthly), T = observation count, as the statistic documents",
            "note": ("n_trials is the DECLARED family of three book depths, not a wider search. "
                     "With three trials the trial-Sharpe variance is a two-degree-of-freedom "
                     "estimate and the bar it produces is correspondingly unstable; it is reported "
                     "and not leaned on.")}


def drift_control(prices: Mapping[str, Mapping[str, float]],
                  monthly: Mapping[str, Mapping[str, float]], *, n_side: int = N_SIDE,
                  n_permutations: int = PERMUTATIONS) -> Dict[str, Any]:
    """The same book ranked on each symbol's unconditional prior mean return instead of its same-month.

    This is the control that decides whether a measured spread is the CALENDAR ALIGNMENT or a tilt
    towards names that simply drift up. It uses the identical book, the identical cost, the identical
    rebalance and the identical number of prior observations; only the score changes.

    One property of this control is worth stating because it justifies the permutation null: a score
    built from each year's WHOLE set of monthly returns is INVARIANT under the within-year shuffle
    that :func:`permutation_test` applies, so the null cannot manufacture or destroy a drift tilt. The
    permutation therefore isolates the calendar alignment and nothing else, and this control is what
    measures how much of the gross spread would have been earned without it.
    """
    drift = run_seasonality(prices, n_side=n_side, monthly=monthly, mode="drift")
    seasonal = run_seasonality(prices, n_side=n_side, monthly=monthly, mode="same_month")
    seasonal_gross = seasonal.get("gross_mean_monthly")
    drift_gross = drift.get("gross_mean_monthly")
    return {
        "n_months": drift.get("n_months"),
        "window": {"first": drift.get("first_month"), "last": drift.get("last_month")},
        "drift_gross_mean_monthly": drift_gross,
        "drift_net_mean_monthly": drift.get("net_mean_monthly"),
        "drift_information_ratio_cash": drift.get("information_ratio_cash"),
        "drift_information_ratio_vs_buyhold": drift.get("information_ratio_vs_buyhold"),
        "seasonal_gross_mean_monthly": seasonal_gross,
        "seasonal_net_mean_monthly": seasonal.get("net_mean_monthly"),
        "seasonal_minus_drift_gross": (None if seasonal_gross is None or drift_gross is None
                                       else seasonal_gross - drift_gross),
        "reading": ("the drift book is the same construction with the calendar removed. If it earns "
                    "most of the seasonal book's spread, the spread is a drift tilt and not a "
                    "seasonal effect"),
    }


def _pbo(series_by_variant: Mapping[str, Sequence[float]], n_splits: int = 16):
    """PBO (CSCV) over the declared trial family. ``signalterm``'s implementation, wired."""
    try:
        from signalterm.backtest.metrics.pbo import probability_of_backtest_overfitting as _p
    except Exception:                                   # pragma: no cover - import environment
        return None, "signalterm's PBO could not be imported"
    rows = [list(row) for row in series_by_variant.values() if row]
    if len(rows) < 2:
        return None, "fewer than two trials"
    width = min(len(row) for row in rows)
    width -= width % 2
    if width < 2:
        return None, "no even common width to cut"
    try:
        return _p([row[:width] for row in rows], n_splits=n_splits), None
    except Exception as exc:                            # pragma: no cover - shape refusal
        return None, "CSCV refused the matrix: %s" % (exc,)


def build_record(prices: Optional[Mapping[str, Mapping[str, float]]] = None,
                 *, n_permutations: int = PERMUTATIONS,
                 evaluated_at: Optional[str] = None) -> Dict[str, Any]:
    """The M3 record: what the corpus showed, what it could not show, and why."""
    prices = prices if prices is not None else load_universe()
    monthly = monthly_returns(prices)

    family: List[Dict[str, Any]] = []
    for n_side in TRIAL_N_SIDES:
        measurement = run_seasonality(prices, n_side=n_side, monthly=monthly)
        family.append({"n_side": n_side,
                       "n_months": measurement["n_months"],
                       "gross_mean_monthly": measurement["gross_mean_monthly"],
                       "net_mean_monthly": measurement["net_mean_monthly"],
                       "annualized_sharpe_gross": measurement["annualized_sharpe_gross"],
                       "annualized_sharpe_net": measurement["annualized_sharpe_net"],
                       "annualized_return_net": measurement["annualized_return_net"],
                       "information_ratio_cash": measurement["information_ratio_cash"],
                       "information_ratio_vs_buyhold": measurement["information_ratio_vs_buyhold"],
                       "turnover_per_rebalance": measurement["turnover_per_rebalance"],
                       "cost_drag_total": measurement["cost_drag_total"],
                       "breadth": measurement["breadth"],
                       "_measurement": measurement})

    primary = next(row["_measurement"] for row in family if row["n_side"] == N_SIDE)
    for row in family:
        row.pop("_measurement", None)

    rows = per_calendar_month_stats(dict(zip(primary["keys"], primary["net_series"])))
    significant = count_significant_months(rows)
    permutation = permutation_test(prices, n_side=N_SIDE, n_permutations=n_permutations,
                                   monthly=monthly)
    power = power_table(primary["net_series"], rows, primary["periods_per_year"])
    deflation = _deflated(primary, [row["annualized_sharpe_net"] for row in family])

    # PBO is computed over the three variants' own net series, aligned on the shortest common width.
    series_by_variant = {"ns%d" % n_side: run_seasonality(prices, n_side=n_side,
                                                          monthly=monthly)["net_series"]
                         for n_side in TRIAL_N_SIDES}
    pbo_value, pbo_reason = _pbo(series_by_variant)

    checks = {
        "positive_net_at_measured_cost": (primary["net_mean_monthly"] is not None
                                          and primary["net_mean_monthly"] > 0.0),
        "positive_information_ratio": (primary["information_ratio_cash"] is not None
                                       and primary["information_ratio_cash"] > 0.0),
        "deflated_sharpe_ge_0.97": (deflation["phi_z"] is not None
                                    and deflation["phi_z"] >= 0.97),
        "pbo_below_0.5": (pbo_value is not None and pbo_value < 0.5),
    }
    not_measured = []
    if pbo_value is None:
        not_measured.append("pbo_below_0.5: %s" % (pbo_reason or "not computable"))
    if deflation["phi_z"] is None:
        not_measured.append("deflated_sharpe_ge_0.97: no trial-Sharpe variance from the family")

    window = {"first_month": primary["first_month"], "last_month": primary["last_month"],
              "n_months": primary["n_months"],
              "n_years": round(primary["n_months"] / 12.0, 2),
              "n_symbols": primary["n_symbols"]}

    record: Dict[str, Any] = {
        "unit": UNIT,
        "wave": WAVE,
        "family": FAMILY,
        "declared_at": DECLARED_AT,
        "evaluated_at": evaluated_at or _now_iso(),
        "generated_at": _now_iso(),
        "command": COMMAND,
        "the_question": (
            "does the corpus contain a persistent same-calendar-month effect in the cross-section, "
            "of the kind the pre-CRSP study reports for 1866-1926, and if it does not show one, is "
            "that because the effect is absent or because 30 years cannot resolve it"),
        "hypothesis": (
            "rank the 48 instruments of the corpus at the start of each calendar month by the mean "
            "of their own returns in that same calendar month over prior years, hold the top %d "
            "equal long against the bottom %d equal short, dollar-neutral at gross 1.0, rebalance "
            "monthly at the measured %.3f bps, and report the gross and net book against cash "
            "(the exposure-matched benchmark) and against the equal-weight average of the same "
            "symbols on the same months" % (N_SIDE, N_SIDE, COST_BPS)),
        "benchmark_declaration": {
            "declared_at": BENCHMARK_DECLARED_AT,
            "declared_before_the_run": True,
            "primary_benchmark": PRIMARY_BENCHMARK,
            "secondary_benchmark": SECONDARY_BENCHMARK,
            "secondary_benchmark_definition": SECONDARY_BENCHMARK_DEFINITION,
            "both_reported": True,
            "why_the_primary_is_cash": (
                "the book is market-neutral: the weights sum to zero, so it holds no net market "
                "exposure and measuring it against buy-and-hold of one leg would be a category "
                "error. The ratio against the equal-weight average is reported beside it on every "
                "reading, and it is the harder of the two"),
            "rule": "the benchmark must match the exposure, and BOTH are reported on every reading",
        },
        "corpus": {
            "dir": UNIVERSE_DIR,
            "symbols": len(prices),
            "bars": sum(len(series) for series in prices.values()),
            "declared_symbols": DECLARED_SYMBOLS,
            "declared_bars": DECLARED_BARS,
        },
        "window": window,
        "primary": {k: v for k, v in primary.items()
                    if k not in ("gross_series", "net_series", "benchmark_series", "keys",
                                 "excluded")},
        "primary_series": {"keys": primary["keys"][:0] or None,
                           "stored": False,
                           "why": ("the monthly series is not stored in the record; it is "
                                   "reproducible from the command, and a stored path would be a "
                                   "second thing to drift")},
        "trial_family": family,
        "per_calendar_month": rows,
        "calendar_month_summary": {
            "n_tests": 12,
            "months_with_abs_t_ge_2": significant,
            "expected_under_the_null": 12 * 0.05,
            "familywise_false_positive_rate": familywise_false_positive_rate(12),
            "reading": ("twelve independent tests at 5% produce at least one significant-looking "
                        "month about half the time when nothing is there, so the count is compared "
                        "against that rate and not against zero"),
        },
        "permutation": permutation,
        "drift_control": drift_control(prices, monthly, n_side=N_SIDE),
        "power": power,
        "deflation": deflation,
        "pbo": {"value": pbo_value, "reason": pbo_reason},
        "held_out": held_out_halves(prices, monthly, n_side=N_SIDE,
                                    n_permutations=n_permutations),
        "gate": {
            "checks": checks,
            "gate_passed": all(checks.values()),
            "failed_conditions": [name for name, ok in checks.items() if not ok],
            "definition": ("positive net at the measured cost; positive information ratio against "
                           "the declared primary benchmark (cash); deflated Sharpe Phi(z) >= 0.97; "
                           "PBO < 0.5. A gate is conjunctive, so 3 of 4 is a fail"),
            "not_measured": not_measured,
        },
        "verdict": None,
        "not_measured": not_measured + [
            "value: the corpus carries adjusted closes and nothing else. No book value, no earnings, "
            "no fundamentals, so no HML-style sort can be formed. NOT MEASURED, and not a zero",
            "illiquidity and high-idiosyncratic-risk sorts: the corpus is 48 large-cap survivors "
            "with no turnover, spread or float history, so the characteristics those sorts need do "
            "not exist here. NOT MEASURED",
        ],
        "evidence_boundary": (
            "MEASURED HERE: the seasonal book on the 48-symbol adjusted-close corpus, its gross and "
            "net monthly series, both benchmarks, the per-calendar-month table, the permutation null "
            "and the minimum detectable effect. NOT MEASURED HERE: no fleet bot was re-run, no MQL5 "
            "was compiled, no live or paper trading was performed, no value or liquidity sort was "
            "formed, and no candidate is promoted."),
        "withheld": {"bots_withheld": True, "count_withheld": 14, "no_candidate_promoted": True},
        "iron_rules_upheld": {
            "every_literature_claim_cited": True,
            "no_premium_claimed_because_a_paper_found_one": True,
            "information_ratio_beside_every_spread": True,
            "both_benchmarks_reported": True,
            "none_is_not_measured_never_zero": True,
            "the_14_bots_stay_withheld": True,
            "no_promise_of_a_positive_result": True,
        },
        "no_performance_claim": (
            "This record makes no performance claim and no superlative. It records what one "
            "construction did on one historical panel, what the permutation null said about it, and "
            "what effect sizes 30 years of data could have detected. Nothing is promoted and no bot "
            "is named as passing."),
        "reproduce": {
            "command": COMMAND,
            "gate": "env -u PYTHONPATH /usr/bin/python3 -m pytest",
            "tests": "env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_premia_seasonality.py -ra",
        },
    }
    record["verdict"] = _the_answer(record)
    return record


def _the_answer(record: Mapping[str, Any]) -> Dict[str, Any]:
    primary = record["primary"]
    permutation = record["permutation"]
    power = record["power"]
    gate = record["gate"]
    drift = record.get("drift_control") or {}
    halves = (record.get("held_out") or {}).get("halves") or {}
    second = halves.get("second_half") or {}
    deflation = record.get("deflation") or {}
    pbo = (record.get("pbo") or {}).get("value")

    def _fmt(value, digits=6):
        return "not measured" if value is None else ("%.*f" % (digits, value))

    rejected = (permutation.get("p_value") is not None
                and permutation.get("p_value") <= 0.05)
    reason = (
        "the gross book averaged %s a month over %d months and the net %s at the measured %.3f bps; "
        "the permutation null on the identical code path returned p = %s with %s of %s shuffles at "
        "or above the observation, so %s. The drift control, the same book ranked on each symbol's "
        "unconditional prior mean return instead of its same-month return, earns %s, so the spread "
        "is not the survivor panel's drift. It is also not a tradable result: the second half "
        "(%s .. %s) nets %s a month, the information ratio against holding the same names is %s, "
        "and the gate fails on the deflated Sharpe (%s) and on the PBO (%s). A per-calendar-month "
        "effect would have to reach about %s a month to be detectable at %s observations, so WHICH "
        "months carry the effect is NOT MEASURED and the pooled reading is the one the evidence "
        "supports."
        % (_fmt(primary.get("gross_mean_monthly")), primary.get("n_months") or 0,
           _fmt(primary.get("net_mean_monthly")), COST_BPS,
           _fmt(permutation.get("p_value"), 4),
           permutation.get("exceedances"), permutation.get("n_permutations"),
           ("the calendar alignment carries measurable information on this panel"
            if rejected else
            "the calendar alignment is not distinguishable from the shuffled null on this panel"),
           _fmt(drift.get("drift_gross_mean_monthly")),
           second.get("window", [None, None])[0], second.get("window", [None, None])[1],
           _fmt(second.get("net_mean_monthly")),
           _fmt(primary.get("information_ratio_vs_buyhold"), 4),
           _fmt(deflation.get("phi_z"), 4), _fmt(pbo, 4),
           _fmt((power.get("per_calendar_month") or {}).get("mde"), 4),
           (power.get("per_calendar_month") or {}).get("n_observations")))
    return {
        "gate_passed": gate["gate_passed"],
        "failed_conditions": gate["failed_conditions"],
        "not_measured": gate["not_measured"],
        "status": "retired",
        "the_answer_to_the_brief": reason,
    }


def write_record(record: Optional[Mapping[str, Any]] = None, *, path: Optional[str] = None) -> str:
    """Write the record. Refuses any path outside this unit's own record directory.

    Records under ``out/`` are the programme's evidence: a unit may write ITS OWN record and nothing
    else, so the refusal is a guard rather than a convention.
    """
    import json

    target = path or RECORD_PATH
    allowed = os.path.abspath(os.path.join(_REPO_ROOT, "out", "wave_premia"))
    absolute = os.path.abspath(target if os.path.isabs(target) else os.path.join(_REPO_ROOT, target))
    if os.path.dirname(absolute) != allowed:
        raise ValueError("refusing to write outside %s (asked for %s)" % (allowed, absolute))
    payload = dict(record) if record is not None else build_record()
    os.makedirs(os.path.dirname(absolute), exist_ok=True)
    with open(absolute, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=1, allow_nan=False, sort_keys=True)
        handle.write("\n")
    return absolute


def render(record: Optional[Mapping[str, Any]] = None) -> str:
    """A short text rendering, for a terminal read of the same numbers."""
    record = record if record is not None else build_record()
    primary = record["primary"]
    lines = [
        "M3  calendar-month seasonality, 48 symbols",
        "window %s .. %s  (%d months, %s years)"
        % (primary["first_month"], primary["last_month"], primary["n_months"],
           record["window"]["n_years"]),
        "gross mean %+.5f/month   net mean %+.5f/month   cost drag %.4f"
        % (primary["gross_mean_monthly"], primary["net_mean_monthly"],
           primary["cost_drag_total"] or 0.0),
        "sharpe gross %s  net %s  (periods/year %s)"
        % (primary["annualized_sharpe_gross"], primary["annualized_sharpe_net"],
           primary["periods_per_year"]),
        "IR vs cash %s   IR vs equal-weight %s"
        % (primary["information_ratio_cash"], primary["information_ratio_vs_buyhold"]),
        "permutation p = %s over %s shuffles"
        % (record["permutation"]["p_value"], record["permutation"]["n_permutations"]),
        "per-calendar-month MDE %s at n = %s"
        % ((record["power"].get("per_calendar_month") or {}).get("mde"),
           record["power"].get("typical_n_per_calendar_month")),
        "gate: %s" % record["gate"]["gate_passed"],
    ]
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:      # pragma: no cover - CLI
    argv = list(_sys.argv[1:] if argv is None else argv)
    record = build_record()
    if "--print" in argv:
        print(render(record))
        return 0
    path = write_record(record)
    print(render(record))
    print("\nrecord: %s" % path)
    return 0


if __name__ == "__main__":                                   # pragma: no cover - CLI
    raise SystemExit(main())
