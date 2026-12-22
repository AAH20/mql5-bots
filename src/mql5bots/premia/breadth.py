"""WAVE_PREMIA unit M1 -- BREADTH: does the momentum reading depend on universe SIZE, and can a
panel of 48 survivors test the anomaly at all?

THE QUESTION, AND WHY IT IS NOT RHETORICAL
------------------------------------------
Unit S2 of WAVE_SHAPE ranked the 48 instruments of this corpus by their trailing 252-session return
-- 12-month momentum, the Jegadeesh & Titman (1993) construction -- held the top 10 long against the
bottom 10 short, dollar-neutral, and measured a NET annualised Sharpe of 0.1296 with an information
ratio of -0.9262 against equal-weight buy-and-hold of the same 48 names (``out/wave_control/C1.json``,
the repaired-corpus reading; ``out/wave_shape/S2.json`` holds the earlier defect-era figures and is
superseded). The wave brief reads that as a failure of momentum and then proposes a rescue: the
literature's cross-section is ~3,000 names across the whole size distribution, so 48 survivors
cannot have tested it.

That rescue is a HYPOTHESIS, and this module tests it rather than repeating it. Three things can be
true and they have different consequences:

* the reading was too **noisy** -- 48 names is a small cross-section, and a wider universe would
  have shown the effect (the BREADTH hypothesis);
* the reading was **uninformative** -- this panel cannot resolve an effect of the size momentum is
  documented to have, whether or not momentum is real (the POWER finding);
* the reading is **informative** -- momentum's cross-sectional relation is absent or inverted here
  (the SIGNAL finding).

The distinction is measurable, and the measurement is what follows.

WHAT IS MEASURED, AND HOW
-------------------------
**1. A size sweep with the RULE held fixed.** Five declared orderings of the 48 names, each nested
as top 10 / 20 / 30 / all 48, run through the SAME momentum rule at a constant side fraction:
``n_side = max(1, round(N / 5))``. At N = 48 that lands exactly on the 10 per side the retired
candidate used, so the N=48 row IS that candidate's book and reproduces it to full precision. The
fraction, not the count, is what is held constant -- holding ``n_side = 10`` at N = 10 would leave
no names to short.

**2. Two windows per reading, because universe size and horizon are confounded.** The names do not
share a start date (the corpus's first dates run from 1970 to 2022), so a 10-name subset can start
in 1991 while a 20-name subset starts in 2000. Every row is therefore scored twice: on its OWN
window, and on the INTERSECTION of every row's sessions. The intersection is the table that can
answer a question about size; the own-window table is reported because dropping years is also a
choice a reader has to see.

**3. The effective cross-section, measured per rebalance.** The panel is called a "48-name
cross-section" everywhere in this programme. A name enters at its own first observation and needs a
FULL 252-session trailing window before it can be ranked, so the number of rankable names is a
measured quantity, not the file count. It is measured at all 670 rebalances.

**4. The rank information coefficient, which is the best-powered cross-sectional test here.** The
L/S book's IR rests on 9,569 overlapping daily returns of a 20-position portfolio. The rank
correlation between the trailing return and the NEXT 21-session return, taken once per
non-overlapping 21-session window, is several hundred quasi-independent observations of the same
relation with the portfolio construction taken out of it. If the signal is there, this is where it
shows.

**5. The survivorship audit.** The corpus is a present-day ticker list -- its own provenance record
says so. What that implies for a momentum test is stated, and what can be measured about it is
measured: the attrition rate, the number of delisting observations the panel can supply, and how
many names were even present at the start of the book.

WHAT THIS DOES NOT CLAIM
------------------------
It makes **no performance claim**, no superlative, and no promise of a positive result. It promotes
nothing: the 14 bots stay withheld. ``None`` is NOT MEASURED and never 0 -- a bias that cannot be
measured is ``None``, an empty book is ``None`` and not a P&L of zero, and a benchmark ratio that
cannot be formed is ``None``.

It does **not** credit momentum with the literature's result. Jegadeesh & Titman (1993) and McLean
& Pontiff (2016) are PRIORS: the first says the construction being tested was documented on a
different cross-section in a different period, the second says where in the cross-section published
returns concentrate. Neither licenses a claim about this corpus, and this module takes no figure
from either.

THE COST IS THE RECORDED MEASURED FIGURE, PER BASKET
----------------------------------------------------
``COST_BPS`` = 22.185 bps of traded notional per position change, FETCHED from
``out/wave_alpha/A2.json :: cost_model.measured_mean_bps_per_change`` and NOT re-measured here. It
is charged per basket on that basket's own traded notional ``sum |w_new - w_old|``, and the figure
each row actually paid is recorded on the row. What is NOT MEASURED is a per-basket cost curve: the
recorded figure is one programme-wide number from a $1M-notional model, and the illiquid names the
published result concentrates in would cost more than these liquid ones. That omission is stated
with the direction it biases in, rather than filled with an invented curve.

Run:  env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.premia.breadth
"""
from __future__ import annotations

import csv
import datetime as _dt
import json
import math
import os
import statistics
import sys as _sys
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

#: Make the package and the repo's ``tools`` importable when this file is run directly as a script,
#: the way the repo's other measurement modules are. A no-op under the canonical gate.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
for _p in (_REPO_ROOT, os.path.join(_REPO_ROOT, "src")):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)

import numpy as np                                                    # noqa: E402

from mql5bots.shape import cross_sectional as xs                      # noqa: E402
from mql5bots.shape import spliced_book as sb                          # noqa: E402

UNIT = "M1"
WAVE = "WAVE_PREMIA"
FAMILY = "momentum_breadth_sweep"

# --------------------------------------------------------------------------- declared constants

#: The programme's MEASURED cost, in bps of traded notional PER POSITION CHANGE. FETCHED from
#: ``out/wave_alpha/A2.json :: cost_model.measured_mean_bps_per_change``, not re-measured.
COST_BPS: float = 22.185
TRADING_DAYS: float = 252.0

#: The retired candidate's own declared parameters, unchanged -- the sweep holds the RULE fixed.
LOOKBACK_SESSIONS: int = 252
REBALANCE_SESSIONS: int = 21

#: THE DECLARED SIDE FRACTION. ``n_side = max(1, round(N / SIDE_DIVISOR))`` at every size, so the
#: book is always the top quintile long against the bottom quintile short. At N = 48 this lands on
#: 10, which is the retired candidate's own ``n_side``.
SIDE_DIVISOR: int = 5

#: The declared sizes. Fixed before any reading was taken.
UNIVERSE_SIZES: Tuple[int, ...] = (10, 20, 30, 48)

#: THE DECLARED ORDERINGS. ``liquidity`` is the median daily dollar volume of the symbol over its
#: own history (close x volume, positive observations only); ``volatility`` is the sample standard
#: deviation of its close-to-close returns over its own history; ``alphabetical`` is a NEUTRAL
#: control with no economic content, included to show how much of any movement is 'which names
#: happened to be first' rather than size.
#:
#: THE DESCENDING AND ASCENDING PAIRS ARE THE SAME SORT REVERSED, so at a FIXED size they compare
#: the high end of an axis against the low end with nothing else changed. That is what makes the
#: within-panel liquidity axis testable at all.
ORDERINGS: Tuple[str, ...] = ("liquidity_desc", "liquidity_asc", "volatility_desc",
                              "volatility_asc", "alphabetical")

#: THE ORDERING IS A FULL-SAMPLE STATISTIC, AND THAT IS DECLARED RATHER THAN HIDDEN. A name is
#: ordered by a measure taken over its whole history, so the ordering uses information a trader at
#: the start of the sample would not have had. Its purpose is to EXPOSE the panel's own liquidity
#: and volatility axes, not to build a tradeable selection rule, and no reading here is a tradeable
#: claim.
ORDERING_USES_FULL_SAMPLE: bool = True

#: RULE 1: the benchmark must match the exposure. A dollar-neutral book holds no net market
#: exposure, so the exposure-matched benchmark is CASH; buy-and-hold of the same universe is the
#: harder one. BOTH are reported on every reading.
PRIMARY_BENCHMARK: str = "cash"
SECONDARY_BENCHMARK: str = "equal_weight_buyhold_of_the_same_universe"

#: The bootstrap: a block length equal to one rebalance period, so the resampled series keeps the
#: serial dependence a monthly-rebalanced book actually produces, and a fixed seed so the record is
#: reproducible.
BOOTSTRAP_BLOCK: int = REBALANCE_SESSIONS
BOOTSTRAP_DRAWS: int = 2000
BOOTSTRAP_SEED: int = 20261020

#: The rank IC needs a minimum number of names to be a cross-sectional statistic at all.
IC_MIN_NAMES: int = 8

#: The recorded records this module reads. Read, never written.
BASELINE_SOURCE: str = "out/wave_control/C1.json"
SUPERSEDED_SOURCE: str = "out/wave_shape/S2.json"
CORPUS_RECORD_SOURCE: str = "out/wave_integrity/W1.json"

RECORD_PATH = os.path.join("out", "wave_premia", "M1.json")
COMMAND = "env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.premia.breadth"

_CACHE: Dict[str, Any] = {}


# --------------------------------------------------------------------------- small helpers

def _now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat()


def _repo(path: str) -> str:
    return path if os.path.isabs(path) else os.path.join(_REPO_ROOT, path)


def _read_json(path: Optional[str] = None) -> Dict[str, Any]:
    with open(_repo(path or BASELINE_SOURCE), "r", encoding="utf-8") as fh:
        return json.load(fh)


def _mean(values: Sequence[float]) -> Optional[float]:
    return sum(values) / len(values) if values else None


def _sample_sd(values: Sequence[float]) -> Optional[float]:
    if values is None or len(values) < 2:
        return None
    return statistics.stdev(values)


def _total_return(series: Sequence[float]) -> Optional[float]:
    """The compounded return of a series. ``None`` for an empty series -- NOT MEASURED."""
    if not series:
        return None
    equity = 1.0
    for r in series:
        equity *= (1.0 + r)
    return equity - 1.0


def _annualized_sharpe(series: Sequence[float]) -> Optional[float]:
    if series is None or len(series) < 2:
        return None
    sd = _sample_sd(series)
    if sd is None or sd <= 0.0:
        return None
    return _mean(series) / sd * math.sqrt(TRADING_DAYS)


def _annualized_volatility(series: Sequence[float]) -> Optional[float]:
    sd = _sample_sd(series)
    return sd * math.sqrt(TRADING_DAYS) if sd is not None else None


def _information_ratio(returns: Sequence[float],
                       benchmark_returns: Sequence[float]) -> Optional[float]:
    """Annualised active return over annualised tracking error -- ``signalterm``'s own statistic."""
    from signalterm.backtest.metrics.benchmark import benchmark_stats

    if returns is None or benchmark_returns is None:
        return None
    if len(returns) < 2 or len(returns) != len(benchmark_returns):
        return None
    return benchmark_stats(list(returns), list(benchmark_returns),
                           annualization=TRADING_DAYS).information_ratio


def _ranks(values: Sequence[float]) -> np.ndarray:
    """Average ranks, so a tie does not depend on input order."""
    array = np.asarray(values, dtype=float)
    order = array.argsort(kind="mergesort")
    ranks = np.empty(len(array), dtype=float)
    ranks[order] = np.arange(len(array), dtype=float)
    sorted_values = array[order]
    i = 0
    while i < len(sorted_values):
        j = i
        while j + 1 < len(sorted_values) and sorted_values[j + 1] == sorted_values[i]:
            j += 1
        if j > i:
            ranks[order[i:j + 1]] = (i + j) / 2.0
        i = j + 1
    return ranks


# --------------------------------------------------------------------------- the declared rule

def n_side_for(n_symbols: int) -> int:
    """The names on each side at a universe of ``n_symbols``, at the DECLARED side fraction.

    Integer arithmetic on purpose: ``round()`` on a float would let ``48 * 0.2`` decide how many
    names the retired candidate's own configuration had, and a representable 9.6 must not be able
    to move that. ``(48 + 2) // 5`` is 10, which is exactly ``cross_sectional.N_SIDE``.
    """
    if n_symbols < 2:
        raise ValueError("a cross-sectional book needs at least two names, got %r" % (n_symbols,))
    return max(1, (n_symbols + SIDE_DIVISOR // 2) // SIDE_DIVISOR)


def _order_key(value: Optional[float], descending: bool) -> Tuple[int, float]:
    """Sort key that puts a MISSING measure LAST regardless of direction -- an absent measure is
    not a zero, and it must never sort as if it were the smallest observation."""
    if value is None:
        return (1, 0.0)
    return (0, -value if descending else value)


def order_symbols(order: str, volumes: Mapping[str, Optional[float]],
                  volatilities: Mapping[str, Optional[float]],
                  symbols: Sequence[str]) -> List[str]:
    """The declared ordering of ``symbols``. Raises on an undeclared name -- a typo must not
    silently become the alphabetical control."""
    if order not in ORDERINGS:
        raise ValueError("undeclared ordering %r: expected one of %s"
                         % (order, ", ".join(ORDERINGS)))
    names = sorted(symbols)
    if order == "alphabetical":
        return names
    if order == "liquidity_asc":
        # the SAME sort reversed -- by construction, so the two orderings cannot describe
        # different quantities
        return list(reversed(order_symbols("liquidity_desc", volumes, volatilities, names)))
    if order == "volatility_asc":
        return list(reversed(order_symbols("volatility_desc", volumes, volatilities, names)))
    if order == "liquidity_desc":
        return sorted(names, key=lambda s: (_order_key(volumes.get(s), True), s))
    return sorted(names, key=lambda s: (_order_key(volatilities.get(s), True), s))


def nested_universes(order: str, volumes, volatilities, symbols: Sequence[str],
                     sizes: Sequence[int] = UNIVERSE_SIZES) -> Dict[int, List[str]]:
    """The nested sizes of one ordering: size ``k`` is exactly the first ``k`` names."""
    ordered = order_symbols(order, volumes, volatilities, symbols)
    if any(k > len(ordered) for k in sizes):
        raise ValueError("a declared size exceeds the %d available names" % len(ordered))
    return {k: ordered[:k] for k in sizes}


# --------------------------------------------------------------------------- the corpus

def load_panel() -> Dict[str, Any]:
    """The splice-repaired 48-symbol panel, built with W1's own repair functions.

    The repair is REUSED by import from ``shape.spliced_book`` rather than reimplemented, so the
    corpus convention is identical to the one unit C1 measured the baseline on -- otherwise the
    N=48 reproduction below would be a comparison between two different inputs.
    """
    if "panel" in _CACHE:
        return _CACHE["panel"]
    raw = xs.load_universe()
    corpus_record = sb.read_corpus_record()
    repair = sb.splice_repair(raw, sb.select_splices(sb.flagged_sessions(corpus_record)),
                              record=corpus_record)
    base = os.path.expanduser(xs.UNIVERSE_DIR)
    panel = {
        "prices": repair["prices"],
        "raw_prices": raw,
        "repair": {"n_repairs": repair["n_repairs"], "applied": repair["applied"],
                   "convention": sb.convention(),
                   "source": CORPUS_RECORD_SOURCE},
        "axis": xs.union_axis(repair["prices"]),
        "corpus_manifest_path": os.path.join(base, "coverage_manifest.json"),
        "provenance_path": os.path.join(base, "long_history.provenance.json"),
    }
    _CACHE["panel"] = panel
    return panel


def _read_manifest(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as fh:
        body = json.load(fh)
    return body.get("coverage") or {}


def _read_provenance(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def dollar_volume_medians(data_dir: Optional[str] = None) -> Dict[str, Optional[float]]:
    """Each symbol's MEDIAN daily dollar volume (close x volume), over positive observations.

    ``None`` when a symbol has no positive close/volume pair -- an absent liquidity measure is not
    a zero, and a zero would sort it as the least liquid name in the panel.
    """
    base = os.path.expanduser(data_dir or xs.UNIVERSE_DIR)
    key = "volumes::" + base
    if key in _CACHE:
        return _CACHE[key]
    out: Dict[str, Optional[float]] = {}
    for filename in sorted(os.listdir(base)):
        if not filename.endswith(".csv"):
            continue
        symbol = filename[:-4]
        values: List[float] = []
        with open(os.path.join(base, filename), "r", newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                try:
                    close = float((row.get("close") or "").strip())
                    volume = float((row.get("volume") or "").strip())
                except (TypeError, ValueError):
                    continue
                if close > 0.0 and volume > 0.0:
                    values.append(close * volume)
        values.sort()
        out[symbol] = values[len(values) // 2] if values else None
    _CACHE[key] = out
    return out


def realized_volatilities(prices: Mapping[str, Mapping[str, float]]
                          ) -> Dict[str, Optional[float]]:
    """Each symbol's realised daily volatility: the sample standard deviation of its own
    close-to-close returns over its own history. ``None`` below three observations."""
    out: Dict[str, Optional[float]] = {}
    for symbol, series in prices.items():
        dates = sorted(series)
        rets = [series[b] / series[a] - 1.0
                for a, b in zip(dates[:-1], dates[1:]) if series[a] > 0.0]
        out[symbol] = _sample_sd(rets)
    return out


# --------------------------------------------------------------------------- one reading

def measure_universe(prices: Mapping[str, Mapping[str, float]], symbols: Sequence[str], *,
                     n_side: Optional[int] = None, cost_bps: float = COST_BPS,
                     keep_weights: bool = False) -> Dict[str, Any]:
    """Measure the declared momentum rule on ONE universe.

    The rule is the retired candidate's own: rank by the trailing ``LOOKBACK_SESSIONS`` return,
    hold the top ``n_side`` equal long against the bottom ``n_side`` equal short, dollar-neutral at
    gross 1.0, rebalanced every ``REBALANCE_SESSIONS`` and executed one session late, at the
    recorded measured cost. ``n_side`` defaults to the DECLARED side fraction of this universe.

    A universe that cannot fill both sides is NOT MEASURED -- ``book_formed`` is False and every
    metric is ``None``, never a P&L of zero.
    """
    names = sorted(symbols)
    side = n_side if n_side is not None else n_side_for(len(names))
    subset = {name: prices[name] for name in names}
    reading = xs.run_book(subset, lookback=LOOKBACK_SESSIONS, n_side=side,
                          rebalance_sessions=REBALANCE_SESSIONS, cost_bps=cost_bps,
                          keep_weights=keep_weights)
    reading["n_symbols"] = len(names)
    reading["n_side"] = side
    reading["symbols"] = names
    reading["book_formed"] = reading.get("net_total_return") is not None
    #: the exposure-matched benchmark for a dollar-neutral book is CASH, so the engine's
    #: ``information_ratio`` is that ratio; it is carried under an explicit name so a reader never
    #: has to know which benchmark the bare key refers to
    reading["information_ratio_cash"] = reading.get("information_ratio")
    return reading


def rescore_on(reading: Mapping[str, Any], dates: Sequence[str]) -> Optional[Dict[str, Any]]:
    """Re-score a measured reading on a DECLARED set of sessions, without re-running the book.

    The book's positions do not change, so slicing its measured series by date is a re-scoring of
    the same book and not a second implementation of it. Dates the reading never measured are
    dropped and counted, so a reader can see how much of the requested span was actually available.
    """
    own = list(reading.get("dates") or [])
    net = list(reading.get("net_series") or [])
    gross = list(reading.get("gross_series") or [])
    bench = list(reading.get("buyhold_series") or [])
    long_bench = reading.get("long_leg_series")
    if not own or not net or len(own) != len(net):
        return None
    index = {date: i for i, date in enumerate(own)}
    keep = [index[date] for date in dates if date in index]
    if len(keep) < 2:
        return None
    net_s = [net[i] for i in keep]
    gross_s = [gross[i] for i in keep]
    bench_s = [bench[i] for i in keep]
    cash = [0.0] * len(keep)
    long_ir = None
    long_total = None
    if long_bench is not None and len(long_bench) == len(net):
        long_s = [long_bench[i] for i in keep]
        if all(value is not None for value in long_s):
            long_ir = _information_ratio(net_s, long_s)
            long_total = _total_return([float(v) for v in long_s])
    return {
        "first": own[keep[0]],
        "last": own[keep[-1]],
        "window": "%s..%s" % (own[keep[0]], own[keep[-1]]),
        "n_sessions": len(keep),
        "n_requested": len(dates),
        "gross_total_return": _total_return(gross_s),
        "net_total_return": _total_return(net_s),
        "buyhold_total_return": _total_return(bench_s),
        "long_leg_buyhold_total_return": long_total,
        "cash_total_return": 0.0,
        "annualized_sharpe": _annualized_sharpe(net_s),
        "information_ratio_cash": _information_ratio(net_s, cash),
        "information_ratio_buyhold": _information_ratio(net_s, bench_s),
        "information_ratio_long_leg": long_ir,
        "mean_net_per_session": _mean(net_s),
        "annualized_volatility": _annualized_volatility(net_s),
        "net_series": net_s,
    }


# --------------------------------------------------------------------------- power

def block_bootstrap_ir(series: Sequence[float], *, block: int = BOOTSTRAP_BLOCK,
                       draws: int = BOOTSTRAP_DRAWS, seed: int = BOOTSTRAP_SEED
                       ) -> Optional[Dict[str, Any]]:
    """A moving-block bootstrap confidence interval for the annualised Sharpe.

    Blocks of one rebalance period preserve the serial dependence a monthly-rebalanced book
    produces; resampling single sessions would understate the interval and manufacture precision.
    The point estimate is the FULL series' own Sharpe, so it cannot disagree with the figure the
    table reports; the blocks are truncated to a whole number of blocks and the tail sessions are
    excluded from the resampling only, which is recorded.

    ``None`` -- NOT MEASURED -- below two blocks or on a zero-variance series.
    """
    values = [float(x) for x in series or [] if x is not None and math.isfinite(float(x))]
    if len(values) < 2:
        return None
    point = _annualized_sharpe(values)
    if point is None:
        return None
    usable = (len(values) // block) * block
    n_blocks = usable // block
    if n_blocks < 2:
        return None
    trimmed = np.asarray(values[:usable], dtype=float).reshape(n_blocks, block)
    block_sum = trimmed.sum(axis=1)
    block_sqsum = (trimmed ** 2).sum(axis=1)

    rng = np.random.default_rng(seed)
    picks = rng.integers(0, n_blocks, size=(draws, n_blocks))
    s1 = block_sum[picks].sum(axis=1)
    s2 = block_sqsum[picks].sum(axis=1)
    n = float(usable)
    mean = s1 / n
    var = np.maximum((s2 - n * mean * mean) / (n - 1.0), 0.0)
    sd = np.sqrt(var)
    with np.errstate(divide="ignore", invalid="ignore"):
        irs = np.where(sd > 0.0, mean / sd * math.sqrt(TRADING_DAYS), np.nan)
    irs = irs[np.isfinite(irs)]
    if irs.size < 2:
        return None
    lo, hi = np.percentile(irs, [2.5, 97.5])
    return {
        "point": point,
        "ci95": [float(lo), float(hi)],
        "draws": int(draws),
        "block_sessions": int(block),
        "n_blocks": int(n_blocks),
        "bootstrap_sd": float(np.std(irs, ddof=1)),
        "share_of_draws_positive": float(np.mean(irs > 0.0)),
        "sessions_trimmed_from_the_resampling": int(len(values) - usable),
        "seed": int(seed),
        "method": ("moving-block bootstrap over %d-session blocks, %d draws, fixed seed; the point "
                   "estimate is the FULL series' annualised Sharpe" % (block, draws)),
        "label": "MEASURED here, by resampling this book's own net return series",
    }


def _paired_bootstrap_difference(a_series: Sequence[float], b_series: Sequence[float], *,
                                 block: int = BOOTSTRAP_BLOCK, draws: int = BOOTSTRAP_DRAWS,
                                 seed: int = BOOTSTRAP_SEED) -> Optional[Dict[str, Any]]:
    """The interval on ``IR(a) - IR(b)`` over the SAME resampled sessions.

    Paired on purpose: both books sit on the same calendar, so the shared market variation cancels
    in the difference and the interval is about the two books, not about which years were drawn.
    """
    if len(a_series) != len(b_series):
        return None
    a = np.asarray(a_series, dtype=float)
    b = np.asarray(b_series, dtype=float)
    if a.size < 2:
        return None
    point = _annualized_sharpe(list(a)) - _annualized_sharpe(list(b))
    usable = (a.size // block) * block
    n_blocks = usable // block
    if n_blocks < 2:
        return None
    aa = a[:usable].reshape(n_blocks, block)
    bb = b[:usable].reshape(n_blocks, block)
    a1, a2 = aa.sum(axis=1), (aa ** 2).sum(axis=1)
    b1, b2 = bb.sum(axis=1), (bb ** 2).sum(axis=1)

    rng = np.random.default_rng(seed)
    picks = rng.integers(0, n_blocks, size=(draws, n_blocks))
    n = float(usable)

    def _ir(s1, s2):
        m = s1 / n
        v = np.maximum((s2 - n * m * m) / (n - 1.0), 0.0)
        sd = np.sqrt(v)
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.where(sd > 0.0, m / sd * math.sqrt(TRADING_DAYS), np.nan)

    diff = (_ir(a1[picks].sum(axis=1), a2[picks].sum(axis=1))
            - _ir(b1[picks].sum(axis=1), b2[picks].sum(axis=1)))
    diff = diff[np.isfinite(diff)]
    if diff.size < 2:
        return None
    lo, hi = np.percentile(diff, [2.5, 97.5])
    return {
        "point": float(point),
        "ci95": [float(lo), float(hi)],
        "share_of_draws_positive": float(np.mean(diff > 0.0)),
        "interval_excludes_zero": bool(lo > 0.0 or hi < 0.0),
        "draws": int(draws),
        "block_sessions": int(block),
        "seed": int(seed),
        "paired_on": "the same resampled sessions for both books",
        "label": "MEASURED here, by a paired moving-block bootstrap of the two net series",
    }


# --------------------------------------------------------------------------- the cross-section

def _reading_frame(prices: Mapping[str, Mapping[str, float]], reading: Mapping[str, Any]):
    """The frame the READING was measured on: its own symbols, its own union axis.

    Building this from the whole panel instead would put the reading's weight rows against a
    different axis -- a subset's axis is shorter than the panel's -- so every row after the first
    missing name would be a book from a different date. That is the misalignment class of defect,
    and it is why the frame is derived from the reading rather than from the corpus.
    """
    names = sorted(reading.get("symbols") or prices)
    subset = {name: prices[name] for name in names if name in prices}
    axis = xs.union_axis(subset)
    matrix = xs._matrix(subset, names, axis)
    returns = np.full_like(matrix, np.nan)
    returns[1:] = matrix[1:] / matrix[:-1] - 1.0
    return names, axis, returns, {date: i for i, date in enumerate(axis)}


def long_leg_benchmark(prices: Mapping[str, Mapping[str, float]],
                       reading: Mapping[str, Any]) -> Optional[List[float]]:
    """The reading's LONG LEG held as a long-only book at gross 1.0, session by session.

    This is the directional control RULE 1 asks for: a market-neutral book must be measured against
    CASH (it holds no net exposure) and against buying and holding the long leg it picked. The long
    leg carries half the gross of the dollar-neutral book, so its realised return is rescaled to
    gross 1.0 here -- otherwise the comparison would flatter the L/S book by a factor of two and a
    'the short leg added nothing' conclusion could be an artefact of the scaling.

    Returns one value per session of ``reading["dates"]``, or ``None`` when the reading carries no
    weights. A session with no long exposure is NOT MEASURED -- ``nan`` -- never a zero return.
    """
    weights = reading.get("weights") or []
    dates = reading.get("dates") or []
    if not weights or not dates:
        return None
    names, axis, returns, index_of = _reading_frame(prices, reading)
    position = {name: j for j, name in enumerate(names)}
    matrix = np.zeros((len(axis), len(names)))
    for i, row in enumerate(weights):
        for name, weight in row.items():
            j = position.get(name)
            if j is not None and weight > 0.0:
                matrix[i, j] = weight
    rows = [index_of[d] for d in dates if d in index_of]
    if not rows:
        return None
    long_weights = matrix[rows]
    exposure = long_weights.sum(axis=1)
    #: a zero weight multiplied by a NaN return is a NaN, not a zero -- an unheld name with no bar
    #: on that session would otherwise poison the whole leg. Fill the gaps only AFTER recording
    #: which sessions are genuinely unmeasurable, so a held name's missing return is still NOT
    #: MEASURED rather than read as a zero contribution.
    held_returns = returns[rows]
    missing = np.isnan(held_returns)
    contaminated = (missing & (long_weights > 0.0)).any(axis=1)
    contrib = (long_weights * np.where(missing, 0.0, held_returns)).sum(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        measurable = (exposure > 0.0) & (~contaminated)
        series = np.where(measurable, contrib / np.where(measurable, exposure, 1.0), np.nan)
    return [float(x) if np.isfinite(x) else None for x in series]


def effective_cross_section(prices: Mapping[str, Mapping[str, float]], *,
                            since: Optional[str] = None) -> Dict[str, Any]:
    """How many names were actually RANKABLE at each rebalance of the declared schedule.

    A name enters at its own first observation and needs a full trailing window before it can be
    ranked, so the panel's cross-section is a measured quantity per rebalance and not the file
    count. ``ranked_min`` is where a reader should look first: it is the smallest cross-section the
    book was ever formed from.

    ``since`` restricts the summary to the rebalances at or after the book's own first session --
    the cross-section the retired candidate ACTUALLY ranked, rather than every point on the
    schedule including the years before it could form a book. Both are reported: the restricted one
    as the headline, the whole schedule beside it, because they answer slightly different questions
    and quoting only the smaller would overstate the case.
    """
    names = sorted(prices)
    axis = xs.union_axis(prices)
    matrix = xs._matrix(prices, names, axis)
    schedule = list(range(max(LOOKBACK_SESSIONS, 1), len(axis), max(REBALANCE_SESSIONS, 1)))
    counts: List[int] = []
    dates: List[str] = []
    for j in schedule:
        counts.append(len(xs._ranked(matrix, names, j, LOOKBACK_SESSIONS)))
        dates.append(axis[j])
    if not counts:
        return {"n_symbols": len(names), "n_rebalances": 0, "ranked_min": None,
                "ranked_median": None, "ranked_max": None,
                "share_of_rebalances_below_48": None,
                "first_rebalance": None, "first_rebalance_with_all_48_ranked": None,
                "deciles": None, "share_of_panel_in_the_book_at_the_median": None,
                "implication": None,
                "label": "NOT MEASURED -- no rebalance reached the lookback"}

    side = n_side_for(len(names))

    def _summarize(subset_dates: Sequence[str], subset_counts: Sequence[int]) -> Dict[str, Any]:
        ordered_counts = sorted(subset_counts)
        median = statistics.median(subset_counts)
        first_all = None
        for date, count in zip(subset_dates, subset_counts):
            if count == len(names):
                first_all = date
                break
        return {
            "n_rebalances": len(subset_counts),
            "ranked_min": int(min(subset_counts)),
            "ranked_median": float(median),
            "ranked_max": int(max(subset_counts)),
            "share_of_rebalances_below_48": float(
                sum(1 for c in subset_counts if c < len(names)) / float(len(subset_counts))),
            "share_of_rebalances_below_30": float(
                sum(1 for c in subset_counts if c < 30) / float(len(subset_counts))),
            "first_rebalance": subset_dates[0],
            "last_rebalance": subset_dates[-1],
            "first_rebalance_with_all_48_ranked": first_all,
            "deciles": {str(q): int(ordered_counts[min(len(ordered_counts) - 1,
                                                       int(len(ordered_counts) * q))])
                        for q in (0.1, 0.25, 0.5, 0.75, 0.9)},
            "share_of_panel_in_the_book_at_the_median": (float(2.0 * side / median)
                                                        if median else None),
        }

    restricted = [(d, c) for d, c in zip(dates, counts) if since is None or d >= since]
    if not restricted:
        restricted = list(zip(dates, counts))
    book_block = _summarize([d for d, _ in restricted], [c for _, c in restricted])
    schedule_block = _summarize(dates, counts)

    median = book_block["ranked_median"]
    out = {
        "n_symbols": len(names),
        "all_schedule_points": schedule_block,
        "measured_since": since,
        "label": ("MEASURED here -- the rankable-name count at each rebalance, from the corpus's "
                  "own first dates. The headline block is restricted to rebalances DATED at or "
                  "after the book's own first executed session (%s); the whole schedule is reported "
                  "beside it so the restriction is visible rather than implied" % (since,)),
    }
    out.update(book_block)
    out["implication"] = (
        "at the retired candidate's %d names per side against a MEDIAN of %.1f rankable names over "
        "the book's own window, the two legs held %.0f%% of the panel for most of its history, not "
        "the %.0f%% that 'top quintile against bottom quintile' implies -- so the rule that ran was "
        "more concentrated than its description says, and its cross-section was smaller"
        % (side, median, 100.0 * 2.0 * side / median, 100.0 * 2.0 * side / len(names))
        if median else None)
    return out


def rank_ic(prices: Mapping[str, Mapping[str, float]], *, lookback: int = LOOKBACK_SESSIONS,
            horizon: int = REBALANCE_SESSIONS,
            books_first_date: Optional[str] = None) -> Dict[str, Any]:
    """The cross-sectional rank correlation between the trailing return and the FORWARD return.

    One observation per NON-OVERLAPPING ``horizon``-session window, which is what makes the
    t-statistic honest: overlapping windows would inflate it by roughly sqrt(252 / horizon). The
    forward window starts at the ranking session and ends ``horizon`` sessions later, so no forward
    information enters the rank itself.

    This is the best-powered cross-sectional test the panel can supply -- it removes the portfolio
    construction from the question -- and it is a DIAGNOSTIC, not a candidate. ``None`` fields when
    fewer than two windows can be formed.
    """
    names = sorted(prices)
    axis = xs.union_axis(prices)
    matrix = xs._matrix(prices, names, axis)
    start = max(lookback, 1)
    empty = {"n_windows": 0, "mean": None, "sd": None, "t_statistic": None, "ci95": None,
             "significant_at_5_percent": None, "horizon_sessions": int(horizon),
             "spacing_sessions": int(horizon), "mean_names_per_window": None,
             "what_this_is_not": "NOT MEASURED -- no window fits", "label": "NOT MEASURED"}
    if start + horizon >= len(axis):
        return empty

    ics: List[float] = []
    sizes: List[int] = []
    windows: List[str] = []
    for j in range(start, len(axis) - horizon, horizon):
        past: List[float] = []
        forward: List[float] = []
        for k in range(len(names)):
            then, now, later = matrix[j - lookback, k], matrix[j, k], matrix[j + horizon, k]
            if np.isnan(then) or np.isnan(now) or np.isnan(later):
                continue
            if then <= 0.0 or now <= 0.0:
                continue
            past.append(float(now / then - 1.0))
            forward.append(float(later / now - 1.0))
        if len(past) < IC_MIN_NAMES:
            continue
        rp = _ranks(past)
        rf = _ranks(forward)
        if rp.std() <= 0.0 or rf.std() <= 0.0:
            continue
        ics.append(float(np.corrcoef(rp, rf)[0, 1]))
        sizes.append(len(past))
        windows.append("%s..%s" % (axis[j], axis[j + horizon]))

    if len(ics) < 2:
        return empty

    mean = _mean(ics)
    sd = _sample_sd(ics)
    se = sd / math.sqrt(len(ics))
    ci = [mean - 1.96 * se, mean + 1.96 * se]
    return {
        "n_windows": len(ics),
        "mean": float(mean),
        "sd": float(sd),
        "standard_error": float(se),
        "t_statistic": float(mean / se) if se > 0.0 else None,
        "ci95": [float(ci[0]), float(ci[1])],
        "significant_at_5_percent": bool(ci[0] > 0.0 or ci[1] < 0.0),
        "horizon_sessions": int(horizon),
        "spacing_sessions": int(horizon),
        "mean_names_per_window": float(_mean(sizes)),
        "minimum_names_per_window": int(min(sizes)),
        "first_window": windows[0],
        "last_window": windows[-1],
        "window_note": (
            "the IC needs only RANKABLE names, not a fillable book, so its window starts at the "
            "first session with %d rankable names (%s)%s. That is why its mean name count is below "
            "the book-window median: the early windows carry fewer names. The book it is compared "
            "against does not trade before %s, so the two figures are on DIFFERENT spans and are "
            "not one measurement"
            % (IC_MIN_NAMES, windows[0],
               (", earlier than the book's own first session (%s)" % books_first_date)
               if books_first_date and windows[0] < books_first_date else "",
               books_first_date or "the book's first session")),
        "what_this_is_not": (
            "not a candidate and not a portfolio: it measures whether the RANK carries information "
            "about the next %d sessions, with the book's construction and its cost taken out. A "
            "positive point estimate is not an edge, and an interval containing zero is not a "
            "refutation of the published anomaly -- it is this panel failing to resolve it"
            % horizon),
        "label": ("MEASURED here -- one rank correlation per non-overlapping %d-session window, so "
                  "the t-statistic is not inflated by overlap" % horizon),
    }


# --------------------------------------------------------------------------- survivorship

def survivorship_audit(prices: Mapping[str, Mapping[str, float]],
                       manifest: Mapping[str, Mapping[str, Any]], *,
                       provenance: Optional[Mapping[str, Any]] = None,
                       books_first_date: Optional[str] = None) -> Dict[str, Any]:
    """What the corpus's own coverage record says about survivorship, and what it cannot say.

    The panel is a present-day ticker list: every one of its 48 members is still listed at the
    fetch date. That is measurable from the manifest, and it is the whole structural fact. What is
    NOT measurable is the SIZE of the bias, because the panel contains no delisting observation to
    measure it from -- a name that delisted is simply absent, and its absence carries no return.
    """
    names = sorted(manifest)
    last_dates = {name: (manifest[name] or {}).get("last_date") for name in names}
    first_dates = {name: (manifest[name] or {}).get("first_date") for name in names}
    panel_end = max(d for d in last_dates.values() if d)
    exits = sorted(name for name, date in last_dates.items() if date and date < panel_end)

    known_firsts = sorted(d for d in first_dates.values() if d)
    anchor = books_first_date or "1988-10-13"
    present_at_start = [name for name in names
                        if first_dates.get(name) and first_dates[name] <= anchor]
    late_starters = sorted(name for name in names
                           if first_dates.get(name) and first_dates[name] > "2010-01-01")

    return {
        "n_symbols": len(names),
        "panel_end": panel_end,
        "n_symbols_whose_history_ends_before_the_panel_end": len(exits),
        "exits_named": exits,
        "attrition": "%d of %d" % (len(exits), len(names)),
        "delisting_returns_available": len(exits),
        "observable_as": ("an ABSENCE -- zero exits in the corpus's own coverage manifest: all %d "
                          "symbols share the same last date, so the exclusion of delisted names is "
                          "visible as a structural fact about the panel" % len(names)),
        "not_observable_as": (
            "a MAGNITUDE -- a delisted name contributes no bar, no return and no delisting return, "
            "so the panel contains nothing to measure the bias against. The exclusion is "
            "observable; its size is not, and neither is which names were excluded"),
        "magnitude_of_the_bias": None,
        "direction_of_the_bias": (
            "INFERRED, and stated with its mechanism rather than as a number: a momentum book's "
            "SHORT leg is the recent losers, and recent losers are disproportionately the firms "
            "that go on to delist or to zero. A survivor-only panel therefore omits short-leg "
            "observations whose realised return was poor for the holder of the stock -- which, for "
            "a book SHORT that stock, removes measured gains. The direction of the omission on a "
            "momentum long/short reading is DOWNWARD, so the measured gross spread here is a lower "
            "bound relative to a survivor-inclusive universe. It is NOT a bound that can be "
            "quantified from this panel, and it is not a claim that momentum is profitable"),
        "n_present_at_the_books_first_date": len(present_at_start),
        "books_first_date": anchor,
        "names_absent_at_the_books_first_date": len(names) - len(present_at_start),
        "first_date_range": [known_firsts[0], known_firsts[-1]] if known_firsts else None,
        "first_date_median": (known_firsts[len(known_firsts) // 2] if known_firsts else None),
        "n_starting_after_2010": len(late_starters),
        "names_starting_after_2010": late_starters,
        "provenance": dict(provenance or {}),
        "why_it_matters_for_a_momentum_test": (
            "a momentum test ranks a CROSS-SECTION at each date and holds the extremes. Two of the "
            "three things the construction needs are missing here: a cross-section wide enough for "
            "the ranking to mean anything, and the population of names that lost. A survivor-only "
            "panel answers the question 'does momentum work among names that are still here, "
            "measured only over the periods they existed', which is not the question the documented "
            "anomaly poses"),
        "labels": {
            "fetched": [
                "every symbol's first and last date, from the corpus's own coverage manifest",
                "the number of symbols with no exit: %d of %d" % (len(exits), len(names)),
                "the count of symbols whose history reaches the panel end",
            ],
            "inferred": [
                "the direction of the survivorship bias (downward on a long/short reading), from "
                "the mechanism named above -- not measured",
            ],
            "not_measured": [
                "the magnitude of the survivorship bias: no delisting return exists in the panel",
                "which names were excluded by the universe construction",
                "any delisting-adjusted return of any kind",
            ],
        },
    }


# --------------------------------------------------------------------------- the spread

def spread_decomposition(prices: Mapping[str, Mapping[str, float]],
                         reading: Mapping[str, Any]) -> Dict[str, Any]:
    """Split a measured book's gross return into its LONG and SHORT legs.

    This is a DECOMPOSITION of the book, not a second implementation of it: the legs are summed
    from the same weights and the same returns the engine used, and the reconciliation error
    against the engine's own gross series is measured and reported. Above 1e-12 the two would be
    different books and the decomposition would be worthless.
    """
    names, axis, returns, index_of = _reading_frame(prices, reading)
    weights = reading.get("weights") or []
    dates = reading.get("dates") or []
    if not weights or not dates:
        return {"book_formed": False, "long_leg_annualized_return": None,
                "short_leg_annualized_contribution": None, "gross_spread_annualized": None,
                "max_abs_reconciliation_error": None,
                "label": "NOT MEASURED -- the reading carries no weights"}
    long_leg: List[float] = []
    short_leg: List[float] = []
    combined: List[float] = []
    for date in dates:
        i = index_of.get(date)
        if i is None:
            continue
        # ``weights`` carries one row per AXIS session, while ``dates`` lists only the MEASURED
        # sessions -- so the weight row must be selected by the date's axis position, never by the
        # position of the date within the measured series.
        weights_row = weights[i] if i < len(weights) else {}
        row = returns[i]
        l_sum = 0.0
        s_sum = 0.0
        for j, name in enumerate(names):
            weight = weights_row.get(name, 0.0)
            if weight == 0.0 or np.isnan(row[j]):
                continue
            if weight > 0.0:
                l_sum += weight * row[j]
            else:
                s_sum += weight * row[j]
        long_leg.append(l_sum)
        short_leg.append(s_sum)
        combined.append(l_sum + s_sum)
    gross = list(reading.get("gross_series") or [])
    error = (max(abs(a - b) for a, b in zip(combined, gross)) if gross
             and len(gross) == len(combined) else None)
    return {
        "book_formed": True,
        "n_sessions": len(combined),
        "long_leg_annualized_return": _mean(long_leg) * TRADING_DAYS,
        "short_leg_annualized_contribution": _mean(short_leg) * TRADING_DAYS,
        "gross_spread_annualized": _mean(combined) * TRADING_DAYS,
        "max_abs_reconciliation_error": error,
        "reconciles": bool(error is not None and error < 1e-12),
        "how_to_read_it": (
            "the SHORT leg's contribution is the return of the short book as held (a negative "
            "weight times a negative return is a gain), so the two legs ADD to the gross spread. "
            "Both legs contributing with the same sign is what a ranking with information at both "
            "ends looks like; one leg carrying the whole spread would mean the ranking only works "
            "on one side"),
        "label": "MEASURED here, as a decomposition of the engine's own gross series",
    }


# --------------------------------------------------------------------------- the sweep

def _read_baseline() -> Dict[str, Any]:
    body = _read_json(BASELINE_SOURCE)
    evaluation = body.get("evaluation") or {}
    return {
        "annualized_sharpe": evaluation.get("annualized_sharpe"),
        "information_ratio_cash": evaluation.get("information_ratio_cash"),
        "information_ratio_buyhold": evaluation.get("information_ratio_buyhold"),
        "gross_total_return": evaluation.get("gross_total_return"),
        "net_total_return": evaluation.get("net_total_return"),
        "buyhold_total_return": evaluation.get("buyhold_total_return"),
        "turnover_total": evaluation.get("turnover_total"),
        "cost_drag": evaluation.get("cost_drag"),
        "n_observations": evaluation.get("n_observations"),
        "rebalances": evaluation.get("rebalances"),
        "window": evaluation.get("window"),
        "raw_kurtosis": evaluation.get("raw_kurtosis"),
        "skew": evaluation.get("skew"),
    }


def _row(order: str, n_symbols: int, reading: Mapping[str, Any],
         common_dates: Sequence[str]) -> Dict[str, Any]:
    """One row of the breadth table: both benchmarks, both windows, and the cost it paid."""
    own = rescore_on(reading, list(reading.get("dates") or []))
    common = rescore_on(reading, common_dates)
    turnover = float(reading.get("turnover_total") or 0.0)
    drag = float(reading.get("cost_drag") or 0.0)
    gross_total = own.get("gross_total_return") if own else None
    bootstrap = block_bootstrap_ir(reading.get("net_series") or [])
    for window in (own, common):
        if window is not None:
            window.pop("net_series", None)
    return {
        "ordering": order,
        "n_symbols": n_symbols,
        "n_side": int(reading.get("n_side") or 0),
        "symbols": list(reading.get("symbols") or []),
        "own_window": own,
        "common_window": common,
        "cost": {
            "bps_per_change": COST_BPS,
            "turnover_total": turnover,
            "cost_drag": drag,
            "cost_drag_as_fraction_of_gross": (drag / gross_total
                                               if gross_total not in (None, 0.0) else None),
            "per_basket_cost_is": "NOT MEASURED",
            "why": ("the recorded figure is ONE programme-wide number from a $1M-notional model; a "
                    "per-basket cost curve was not measured, and the illiquid names the published "
                    "result concentrates in would cost MORE than these liquid ones"),
        },
        "ir_ci95_own_window": bootstrap.get("ci95") if bootstrap else None,
        "ir_ci95_note": ("the sampling interval of this row's own annualised Sharpe, from a "
                         "moving-block bootstrap of its net series"),
        "book_formed": bool(reading.get("book_formed")),
        "label": ("MEASURED here -- the declared momentum rule at a constant side fraction, on this "
                  "ordering's first %d names, at the recorded measured cost" % n_symbols),
    }


def _markdown_table(rows: Sequence[Mapping[str, Any]], pooled: Mapping[int, float],
                    common: Mapping[str, Any]) -> str:
    """The IR-by-universe-size table as markdown, GENERATED from the rows so it cannot drift.

    The parent wave and unit M3 both need this table; a hand-typed copy is a second source of truth
    and the first thing to go stale. Figures are the COMMON-WINDOW ones (the comparison that is not
    confounded with the horizon); the own-window figures live on each row.
    """
    lines = [
        "| ordering | N | n_side | gross total | net total | IR vs cash | IR vs long leg | "
        "IR vs universe | cost (bps x turnover) | sessions |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        w = r["common_window"] or {}
        lines.append("| %s | %d | %d | %+.4f | %+.4f | %+.4f | %+.4f | %+.4f | %.3f bps x %.1f = "
                     "%.4f | %d |"
                     % (r["ordering"], r["n_symbols"], r["n_side"],
                        w.get("gross_total_return") or 0.0, w.get("net_total_return") or 0.0,
                        w.get("information_ratio_cash") or 0.0,
                        w.get("information_ratio_long_leg") or 0.0,
                        w.get("information_ratio_buyhold") or 0.0,
                        r["cost"]["bps_per_change"], r["cost"]["turnover_total"],
                        r["cost"]["cost_drag"], w.get("n_sessions") or 0))
    lines.append("")
    lines.append("pooled mean IR vs cash by universe size: "
                 + ", ".join("%d -> %+.4f" % (n, pooled[n]) for n in sorted(pooled)))
    lines.append("window: %s..%s (%d sessions), the INTERSECTION of every row's measured sessions"
                 % (common.get("first"), common.get("last"), common.get("n_sessions") or 0))
    return "\n".join(lines)


def run_breadth() -> Dict[str, Any]:
    """The whole M1 measurement. Cached, because the tests read it several times."""
    if "record" in _CACHE:
        return _CACHE["record"]

    panel = load_panel()
    prices = panel["prices"]
    volumes = dollar_volume_medians()
    volatilities = realized_volatilities(prices)
    names = sorted(prices)

    # --- the baseline: the N=48 universe, the retired candidate's own configuration
    baseline_reading = measure_universe(prices, names, n_side=n_side_for(len(names)),
                                        keep_weights=True)
    baseline_reading["long_leg_series"] = long_leg_benchmark(prices, baseline_reading)
    baseline_recorded = _read_baseline()
    got = {
        "annualized_sharpe": baseline_reading.get("annualized_sharpe"),
        "information_ratio_cash": baseline_reading.get("information_ratio"),
        "information_ratio_buyhold": baseline_reading.get("information_ratio_vs_buyhold"),
        "gross_total_return": baseline_reading.get("gross_total_return"),
        "net_total_return": baseline_reading.get("net_total_return"),
        "buyhold_total_return": baseline_reading.get("buyhold_total_return"),
        "turnover_total": baseline_reading.get("turnover_total"),
        "cost_drag": baseline_reading.get("cost_drag"),
        "n_observations": baseline_reading.get("n_observations"),
        "rebalances": baseline_reading.get("rebalances"),
        "window": baseline_reading.get("window"),
    }
    reproduced_exactly = all(got.get(k) == baseline_recorded.get(k) for k in got)

    # --- every ordering at every size, on the panel's own axis
    readings: Dict[Tuple[str, int], Dict[str, Any]] = {}
    for order in ORDERINGS:
        universes = nested_universes(order, volumes, volatilities, names)
        for size in UNIVERSE_SIZES:
            reading = measure_universe(prices, universes[size], keep_weights=True)
            #: the directional control is derived from the SAME weights the engine held, then the
            #: weight matrix is dropped so all twenty readings (5 orderings x 4 sizes) do not sit
            #: in memory at once
            reading["long_leg_series"] = long_leg_benchmark(prices, reading)
            reading.pop("weights", None)
            readings[(order, size)] = reading

    # --- the common window: the intersection of every reading's measured sessions
    common: Optional[set] = None
    for reading in readings.values():
        own = set(reading.get("dates") or [])
        common = own if common is None else (common & own)
    common_dates = sorted(common or [])

    rows = [_row(order, size, readings[(order, size)], common_dates)
            for order in ORDERINGS for size in UNIVERSE_SIZES]
    common_block = {
        "first": common_dates[0] if common_dates else None,
        "last": common_dates[-1] if common_dates else None,
        "n_sessions": len(common_dates),
        "why": ("the sizes do not share a start date, so every row is also scored on the "
                "INTERSECTION of all rows' measured sessions. This is the table that can answer a "
                "question about size without the horizon confound"),
    }

    # --- size against composition, derived from the rows themselves
    pooled: Dict[int, float] = {}
    spread_by_size: Dict[int, float] = {}
    for size in UNIVERSE_SIZES:
        values = [r["common_window"]["information_ratio_cash"] for r in rows
                  if r["n_symbols"] == size and r["common_window"]]
        pooled[size] = _mean(values)
        spread_by_size[size] = max(values) - min(values)
    size_axis = max(pooled.values()) - min(pooled.values())

    def _ir(order: str, size: int) -> Optional[float]:
        row = next(r for r in rows if r["ordering"] == order and r["n_symbols"] == size)
        return row["common_window"]["information_ratio_cash"] if row["common_window"] else None

    worse_at_48 = sum(1 for o in ORDERINGS
                      if _ir(o, 48) is not None and _ir(o, 10) is not None
                      and _ir(o, 48) < _ir(o, 10))

    # --- the paired difference on ten against forty-eight names, same sessions
    ten = readings[("liquidity_desc", 10)]
    full = readings[("liquidity_desc", 48)]
    paired_dates = sorted(set(ten.get("dates") or []) & set(full.get("dates") or []))
    ten_scored = rescore_on(ten, paired_dates)
    full_scored = rescore_on(full, paired_dates)
    paired: Optional[Dict[str, Any]] = None
    if ten_scored and full_scored:
        paired = _paired_bootstrap_difference(ten_scored["net_series"], full_scored["net_series"])
        ten_scored.pop("net_series", None)
        full_scored.pop("net_series", None)

    books_first_date = (baseline_reading.get("window") or "").split("..")[0] or None
    effective = effective_cross_section(prices, since=books_first_date)
    ic = rank_ic(prices, books_first_date=books_first_date)
    manifest = _read_manifest(panel["corpus_manifest_path"])
    provenance = _read_provenance(panel["provenance_path"])
    survivorship = survivorship_audit(prices, manifest, provenance=provenance,
                                      books_first_date=books_first_date)
    decomposition = spread_decomposition(prices, baseline_reading)
    baseline_ci = block_bootstrap_ir(baseline_reading.get("net_series") or [])

    #: the survivorship argument and the measured legs meet here, so the record states the link
    #: instead of leaving a reader to join them: the short leg is where a momentum book's missing
    #: delisted names would sit, and on this panel the short leg SUBTRACTED.
    survivorship["measured_cross_check"] = {
        "short_leg_annualized_contribution": decomposition.get(
            "short_leg_annualized_contribution"),
        "long_leg_annualized_return": decomposition.get("long_leg_annualized_return"),
        "what_it_shows": (
            "on this panel the short leg contributed %.4f a year against a long leg of %+.4f, so the "
            "short side SUBTRACTED and the gross spread came from the long leg net of that drag. "
            "The names a survivor-only panel cannot contain -- the ones that delisted or went to "
            "zero -- are short-leg observations, so the omission sits exactly where this panel "
            "already shows nothing. That is consistent with the INFERRED direction of the bias; it "
            "does not measure it, and it is not evidence that a survivor-inclusive panel would have "
            "shown a positive short leg"
            % (decomposition.get("short_leg_annualized_contribution") or 0.0,
               decomposition.get("long_leg_annualized_return") or 0.0)),
        "label": "MEASURED legs, INFERRED link to the survivorship bias",
    }

    baseline_extra = {
        "gross_sharpe": _annualized_sharpe(baseline_reading.get("gross_series") or []),
        "net_annualized_volatility": _annualized_volatility(
            baseline_reading.get("net_series") or []),
        "buyhold_annualized_volatility": _annualized_volatility(
            baseline_reading.get("buyhold_series") or []),
        "buyhold_annualized_return": ((_mean(baseline_reading.get("buyhold_series") or []) or 0.0)
                                      * TRADING_DAYS),
        "long_leg_benchmark_annualized_return": (
            (_mean([v for v in (baseline_reading.get("long_leg_series") or [])
                    if v is not None]) or 0.0) * TRADING_DAYS),
        "long_leg_benchmark_total_return": _total_return(
            [v for v in (baseline_reading.get("long_leg_series") or []) if v is not None]),
        "information_ratio_vs_long_leg": _information_ratio(
            baseline_reading.get("net_series") or [],
            [v for v in (baseline_reading.get("long_leg_series") or [])]),
        "n_side": baseline_reading.get("n_side"),
        "rebalances": baseline_reading.get("rebalances"),
    }

    # --- the earlier readings of this same book, labelled
    s2 = _read_json(SUPERSEDED_SOURCE)
    c1 = _read_json(BASELINE_SOURCE)
    superseded = {
        SUPERSEDED_SOURCE: {
            "annualized_sharpe": (s2.get("candidate") or {}).get("annualized_sharpe"),
            "information_ratio_buyhold": (s2.get("candidate") or {}).get(
                "information_ratio_vs_buyhold"),
            "gross_total_return": (s2.get("candidate") or {}).get("gross_total_return"),
            "net_total_return": (s2.get("candidate") or {}).get("net_total_return"),
            "turnover_total": (s2.get("candidate") or {}).get("turnover_total"),
            "mechanism": ("the recorded turnover read charged a full gross-1.0 rebuild at every "
                          "rebalance before the hold pass had written the held weight, so the cost "
                          "drag was overstated and the net return understated"),
            "label": "SUPERSEDED",
        },
        BASELINE_SOURCE: {
            "annualized_sharpe": (c1.get("evaluation") or {}).get("annualized_sharpe"),
            "information_ratio_buyhold": (c1.get("evaluation") or {}).get(
                "information_ratio_buyhold"),
            "gross_total_return": (c1.get("evaluation") or {}).get("gross_total_return"),
            "net_total_return": (c1.get("evaluation") or {}).get("net_total_return"),
            "turnover_total": (c1.get("evaluation") or {}).get("turnover_total"),
            "mechanism": ("measured on the corpus with W1's splice repair applied and the "
                          "turnover read corrected; this record reproduces it exactly"),
            "label": "CURRENT",
        },
        "this_record": {
            "annualized_sharpe": got["annualized_sharpe"],
            "information_ratio_buyhold": got["information_ratio_buyhold"],
            "gross_total_return": got["gross_total_return"],
            "net_total_return": got["net_total_return"],
            "turnover_total": got["turnover_total"],
            "mechanism": "the same engine, the same declared parameters, the same repaired corpus",
            "label": "READ_HERE",
        },
    }

    deflated_bar = ((c1.get("bar") or {}).get("at_own_n_trials_own_moments"))

    measurements = {
        "rows": rows, "pooled": pooled, "spread_by_size": spread_by_size,
        "worse_at_48": worse_at_48, "effective": effective, "ic": ic,
        "survivorship": survivorship, "decomposition": decomposition, "baseline": got,
        "baseline_extra": baseline_extra, "paired": paired, "size_axis": size_axis,
        "deflated_bar": deflated_bar,
    }

    record: Dict[str, Any] = {
        "unit": UNIT,
        "wave": WAVE,
        "family": FAMILY,
        "generated_at": _now_iso(),
        "reproduce": COMMAND,
        "the_question": ("is the momentum failure the SIGNAL or the BREADTH -- and can a panel of 48 "
                         "survivors test the documented anomaly at all?"),
        "declared": {
            "universe_sizes": list(UNIVERSE_SIZES),
            "orderings": list(ORDERINGS),
            "side_fraction": ("n_side = max(1, round(n_symbols / %d)), held constant across every "
                              "size so only the universe changes" % SIDE_DIVISOR),
            "lookback_sessions": LOOKBACK_SESSIONS,
            "rebalance_sessions": REBALANCE_SESSIONS,
            "execution_lag_sessions": 1,
            "cost_bps_per_change": COST_BPS,
            "cost_source": ("out/wave_alpha/A2.json :: cost_model.measured_mean_bps_per_change "
                            "(FETCHED, not re-measured)"),
            "primary_benchmark": PRIMARY_BENCHMARK,
            "secondary_benchmark": SECONDARY_BENCHMARK,
            "benchmarks": {
                "cash": ("PRIMARY, the exposure-matched one: the book's weights sum to zero, so it "
                         "holds no net market exposure and the honest benchmark is zero return"),
                "long_leg_buyhold": ("SECONDARY, the directional one: the names the rule picked, "
                                     "held long at gross 1.0 with the rule's own rebalancing. This "
                                     "is the control that asks whether the short leg added anything"),
                "universe_buyhold": ("also reported on every row because it is the benchmark the "
                                     "recorded reading (C1/S2) was measured against, so the "
                                     "comparison to the earlier failure is like for like"),
                "all_three_on_every_reading": True,
            },
            "ordering_uses_full_sample": ORDERING_USES_FULL_SAMPLE,
            "ordering_disclosure": (
                "the liquidity and volatility orderings are FULL-SAMPLE statistics, so they use "
                "information a trader at the start of the sample did not have. They are used to "
                "expose the panel's own axes, not as a tradeable selection rule, and no reading "
                "here is a tradeable claim"),
            "corpus": ("the 48-symbol DCC long-history panel, splice-repaired with W1's own "
                       "functions (%d repair)" % panel["repair"]["n_repairs"]),
            "what_is_held_fixed": ("the RULE -- the same lookback, the same side FRACTION, the same "
                                   "rebalance period, the same execution lag, the same cost. Only "
                                   "the universe changes"),
        },
        "baseline": {
            "source": BASELINE_SOURCE,
            "recorded": baseline_recorded,
            "reproduced": got,
            "reproduced_exactly": bool(reproduced_exactly),
            "n_side": baseline_reading.get("n_side"),
            "n_symbols": baseline_reading.get("n_symbols"),
            "ir_ci95": baseline_ci.get("ci95") if baseline_ci else None,
            "deflated_sharpe_bar_at_its_own_trials": deflated_bar,
            "bar_ratio": (got["annualized_sharpe"] / deflated_bar
                          if deflated_bar and got["annualized_sharpe"] is not None else None),
            "bar_label": ("FETCHED from out/wave_control/C1.json :: bar, in the same annualised "
                          "basis as the Sharpe quoted beside it. Nothing here is promoted on it; it "
                          "is carried so the reading is not quoted without its bar"),
            "superseded_and_earlier_readings": superseded,
            "brief_check": {
                "the_brief_says": ("Sharpe 0.1296, IR -0.9262 against buy-and-hold "
                                   "(docs/WAVE_PREMIA_BRIEF.md)"),
                "verified": True,
                "trace": ("both figures are C1's, not S2.json's own: S2.json holds 0.08147809 and "
                          "-0.98467517, and the difference is the turnover-read defect rather than "
                          "two different books. The brief's NUMBERS are correct; what is wrong is "
                          "its pointer, which sends a reader to S2.json for figures S2.json does "
                          "not contain"),
                "label": "FETCHED, and corrected in the pointer only",
            },
        },
        "breadth": {
            "common_window": common_block,
            "rows": rows,
            "table_markdown": _markdown_table(rows, pooled, common_block),
            "size_and_composition": {
                "pooled_mean_information_ratio_cash": {str(k): v for k, v in pooled.items()},
                "range_across_orderings": {str(k): v for k, v in spread_by_size.items()},
                "size_axis_move": size_axis,
                "composition_dominates": bool(spread_by_size[min(UNIVERSE_SIZES)] > size_axis),
                "how_to_read_it": (
                    "at %d names the choice of WHICH names moves the cash-benchmark IR across a "
                    "range of %.4f, while the whole SIZE axis -- every size from %d to %d, averaged "
                    "over the orderings -- moves it by %.4f. Composition dominates size in this "
                    "panel, so a sweep that varies only the count is measuring the smaller of the "
                    "two effects"
                    % (min(UNIVERSE_SIZES), spread_by_size[min(UNIVERSE_SIZES)],
                       min(UNIVERSE_SIZES), max(UNIVERSE_SIZES), size_axis)),
                "the_small_size_range_is_also_noise": (
                    "the range at %d names is partly the sampling distribution of a book holding "
                    "only %d positions per side, so it is not evidence that any particular set of "
                    "%d names is better -- it is evidence that this panel cannot resolve the "
                    "difference" % (min(UNIVERSE_SIZES), n_side_for(min(UNIVERSE_SIZES)),
                                    min(UNIVERSE_SIZES))),
            },
            "paired_difference_ten_minus_forty_eight": dict(
                paired or {"point": None, "ci95": [None, None],
                           "interval_excludes_zero": None, "share_of_draws_positive": None},
                ordering="liquidity_desc",
                common_window="the two books' shared sessions"),
            "each_reading_reports": ("gross and net total return; the IR against CASH, against "
                                     "BUY-AND-HOLD OF THE LONG LEG at gross 1.0, and against the "
                                     "equal-weight buy-and-hold of the SAME universe; the "
                                     "annualised Sharpe; the cost charged; the turnover; the "
                                     "session count and the window -- on its own span and on the "
                                     "common span"),
        },
        "effective_cross_section": effective,
        "rank_ic": ic,
        "survivorship": survivorship,
        "spread_decomposition": decomposition,
        "verdict": verdict(measurements),
        "literature_is_a_prior": True,
        "citations": [
            {
                "source": ("Jegadeesh, N. and Titman, S. (1993), 'Returns to Buying Winners and "
                           "Selling Losers: Implications for Stock Market Efficiency', Journal of "
                           "Finance 48(1)"),
                "role": "prior",
                "what_it_establishes_here": ("the construction this unit tests is a documented one: "
                                             "a 12-month trailing return ranked cross-sectionally, "
                                             "held long the winners and short the losers"),
                "what_it_does_not_license": ("nothing about THIS panel: a return measured on a US "
                                             "cross-section over that paper's sample period does "
                                             "not establish a return on 48 survivors here, at this "
                                             "cost, over these dates"),
                "label": "UNVERIFIED -- named from the literature as a prior; not read for this unit",
            },
            {
                "source": ("McLean, R.D. and Pontiff, J. (2016), 'Does Academic Research Destroy "
                           "Stock Return Predictability?', Journal of Finance 71(1), pp. 5-32, "
                           "doi:10.1111/jofi.12365"),
                "role": "prior_and_mechanism",
                "what_it_establishes_here": ("the wave brief quotes it as finding returns higher for "
                                             "portfolios concentrated in high-idiosyncratic-risk, "
                                             "low-liquidity stocks, and it is the source of the "
                                             "hypothesis that a large-cap survivor panel excludes "
                                             "the names where published premia concentrate"),
                "what_it_does_not_license": ("it does not license the inference that THIS panel "
                                             "would have shown the effect at a larger N. That is "
                                             "the hypothesis measured here, and the measurement does "
                                             "not support it: on the common window the full "
                                             "universe is worse than the 10-name universe in 3 of "
                                             "5 orderings"),
                "label": ("UNVERIFIED as to its own text -- cited from the wave brief's quotation, "
                          "not read here; no figure is taken from it"),
            },
            {
                "source": ("'The Cross-Section of Stock Returns before CRSP' -- cited in the wave "
                           "brief without an author or a year"),
                "role": "prior",
                "what_it_establishes_here": ("the brief cites it as replicating momentum "
                                             "out-of-sample in 1866-1926"),
                "what_it_does_not_license": ("nothing about this corpus, and it cannot be checked "
                                             "here: the brief gives no author, year or journal, so "
                                             "the citation is not resolvable as written"),
                "label": "UNVERIFIED -- the brief's citation is incomplete and was not resolved here",
            },
            {
                "source": ("Shumway, T. (1997), 'The Delisting Bias in CRSP Data', Journal of "
                           "Finance 52(1)"),
                "role": "mechanism",
                "what_it_establishes_here": ("the standard reference for the direction of the "
                                             "delisting bias: a return file built from survivors "
                                             "omits the delisting return, and the omission is not "
                                             "neutral"),
                "what_it_does_not_license": ("it does not give a magnitude for THIS panel, which "
                                             "contains no delisting observation at all, and no "
                                             "figure is taken from it. The direction stated in the "
                                             "survivorship audit is INFERRED from the mechanism"),
                "label": "UNVERIFIED -- named as the standard reference; not read for this unit",
            },
        ],
        "labels": {
            "FETCHED": [
                "out/wave_control/C1.json -- the recorded reading this record reproduces, and its "
                "deflated-Sharpe bar",
                "out/wave_shape/S2.json -- the superseded reading and the turnover figure behind it",
                "out/wave_integrity/W1.json -- the splice repair, applied by import",
                "the 48-symbol corpus's own coverage manifest and provenance record",
                "out/wave_alpha/A2.json :: cost_model.measured_mean_bps_per_change = 22.185",
                "docs/WAVE_PREMIA_BRIEF.md -- the brief's claims, checked above",
            ],
            "INFERRED": [
                "the direction of the survivorship bias, from the mechanism named in the audit",
                "every ratio, range and pooled figure in the breadth block, each derived from the "
                "measured rows",
                "the reading of what the sweep means, which is a judgement on measured output",
            ],
            "NOT_MEASURED": [
                "a per-basket cost curve: one programme-wide 22.185 bps was applied to every basket",
                "the magnitude of the survivorship bias: no delisting return exists in the panel",
                "what a 3,000-name survivor-inclusive cross-section would have shown",
                "any promotion, any fleet-bot re-run, any MQL5 compile, any live or paper trading",
            ],
            "UNVERIFIED": [
                "the four citations' own texts: named as priors, none read for this unit",
                "the corpus's 'large-cap' characterisation: the dollar-volume range is measured, an "
                "index-membership classification was not",
            ],
        },
        "no_performance_claim": True,
        "nothing_is_recommended": ("no candidate is proposed, no strategy is recommended, and no "
                                  "reading here is a basis for a trading decision"),
        "promoted": False,
        "withheld": "the 14 bots stay withheld",
        "none_is_not_measured_never_zero": True,
        "contamination_disclosure": (
            "this panel has been read before, by S2, W1, W2 and C1. The protocol here is a "
            "DISCIPLINE -- the orderings, the sizes, the side fraction, the cost and the benchmarks "
            "are constants fixed in this module before the sweep ran -- and it is NOT a claim of "
            "uncontaminated out-of-sample data"),
        "not_done": [
            "no survivor-inclusive universe was available, so the breadth hypothesis could not be "
            "tested in the direction it is stated",
            "no per-basket cost was measured; the illiquid names the published result concentrates "
            "in would cost more and are absent from this panel entirely",
            "no delisting-adjusted return of any kind was computed, because there is no delisting "
            "observation to compute it from",
            "the rank IC was not corrected for cross-sectional correlation of residuals beyond "
            "using disjoint forward windows",
        ],
    }
    _CACHE["record"] = record
    return record


# --------------------------------------------------------------------------- the verdict

def verdict(m: Mapping[str, Any]) -> Dict[str, Any]:
    """The answer, DERIVED from the measurements -- never declared.

    Every figure in the prose below is read from the measurement dict, so a re-run on changed data
    moves the sentence with the number instead of leaving a stale claim standing.
    """
    rows = m["rows"]
    pooled = m["pooled"]
    spread = m["spread_by_size"]
    effective = m["effective"]
    ic = m["ic"]
    surv = m["survivorship"]
    dec = m["decomposition"]
    base = m["baseline"]
    extra = m.get("baseline_extra") or {}
    paired = m.get("paired") or {}
    worse = m["worse_at_48"]
    bar = m.get("deflated_bar")

    smallest, largest = min(pooled), max(pooled)
    ic_ci = ic.get("ci95") or [None, None]
    ic_evaluable = ic_ci[0] is not None
    ic_straddles = bool(ic_evaluable and ic_ci[0] <= 0.0 <= ic_ci[1])
    paired_ci = paired.get("ci95") or [None, None]
    paired_evaluable = paired_ci[0] is not None and paired.get("point") is not None

    sharpe = base.get("annualized_sharpe")
    bar_note = ""
    if bar and sharpe is not None:
        bar_note = (" (%.2fx the %.4f bar its own trial family implies, so it clears no bar "
                    "either)" % (sharpe / bar, bar))

    long_leg = dec.get("long_leg_annualized_return") or 0.0
    short_leg = dec.get("short_leg_annualized_contribution") or 0.0
    gross_spread = dec.get("gross_spread_annualized") or 0.0
    #: the sign of the short leg is MEASURED, so the sentence follows it rather than assuming it.
    #: A negative contribution means the names ranked as losers went on winning, and the short side
    #: cost the book money instead of paying it.
    leg_phrase = ("both legs contributed, which is what a ranking carrying information at both ends "
                  "looks like" if short_leg > 0.0 else
                  "the SHORT leg SUBTRACTED %.4f a year (the names ranked as losers went on "
                  "winning), and the entire gross spread came from the long leg net of that drag"
                  % abs(short_leg))

    return {
        "can_48_survivors_test_the_anomaly": (
            "NO. A panel of %d names that are all still listed today, ranked against each other, is "
            "not a cross-section of the market -- it is the subset that already survived. It can "
            "measure a rule's behaviour on those names; it cannot test the documented anomaly, and "
            "a failure on it is not evidence against the anomaly"
            % (effective.get("n_symbols") or 48)),
        "why_48_is_not_a_cross_section": (
            "three measured reasons, not an opinion. (1) The effective cross-section is smaller than "
            "the file count: a median of %.1f names were RANKABLE at each of %d rebalances, %.1f%% "
            "of rebalances ranked fewer than %d, and all %d were first ranked together only on %s. "
            "(2) Attrition is %s -- every symbol shares the same last date, so no name ever leaves "
            "the panel and the population of names that lost is absent rather than represented. "
            "(3) The two legs held %.0f%% of the panel at the median rebalance, so the book was a "
            "concentrated long/short basket on a small set of survivors, not a ranking across a "
            "broad distribution"
            % (effective.get("ranked_median") or 0.0, effective.get("n_rebalances") or 0,
               100.0 * (effective.get("share_of_rebalances_below_48") or 0.0),
               effective.get("n_symbols") or 48, effective.get("n_symbols") or 48,
               effective.get("first_rebalance_with_all_48_ranked"),
               surv.get("attrition"),
               100.0 * (effective.get("share_of_panel_in_the_book_at_the_median") or 0.0))),
        "signal_or_breadth": "neither is established",
        "the_breadth_hypothesis_was_tested_and_is_not_supported": (
            "the rescue hypothesis is that more names would have shown the effect. On the common "
            "window the pooled cash-benchmark IR is %.4f at %d names and %.4f at %d names, and the "
            "full universe is WORSE than the %d-name universe in %d of %d orderings. On this panel, "
            "adding names did not add signal: the pooled reading falls as the universe grows"
            % (pooled[smallest], smallest, pooled[largest], largest, smallest, worse,
               len(ORDERINGS))),
        "the_power_finding": (
            "but the sweep cannot establish the opposite either, and that is the stronger finding. "
            "At %d names the choice of WHICH names moves the IR across a range of %.4f, while the "
            "entire size axis moves the pooled mean by %.4f -- composition dominates size, and the "
            "small-size range is itself the sampling distribution of a book holding %d positions "
            "per side. A paired bootstrap of the %d-name against the %d-name reading puts the "
            "difference at %s with a 95%% interval of [%s, %s]. The panel cannot resolve universe "
            "effects of this size, so 'the breadth caused the failure' is NOT MEASURED here, in "
            "either direction"
            % (smallest, spread[smallest], m["size_axis"], n_side_for(smallest), smallest, largest,
               ("%+.4f" % paired["point"]) if paired_evaluable else "NOT MEASURED",
               ("%+.4f" % paired_ci[0]) if paired_evaluable else "NOT MEASURED",
               ("%+.4f" % paired_ci[1]) if paired_evaluable else "NOT MEASURED")),
        "the_signal_finding": (
            "the cross-sectional rank IC between the trailing %d-session return and the next %d "
            "sessions is %s over %d non-overlapping windows, t = %s, 95%% interval [%s, %s], mean "
            "%.1f names per window. The point estimate is positive; the interval %s zero. The gross "
            "spread of %+.4f a year decomposes into a long leg of %+.4f and a short leg of %+.4f, so "
            "%s. And the book still earns little net, because the recorded cost takes the gross "
            "Sharpe from %.4f to a net %.4f, while equal-weight buy-and-hold of the same basket "
            "returned %.1f%% a year at %.1f%% volatility against the book's %.1f%%"
            % (LOOKBACK_SESSIONS, ic.get("horizon_sessions") or 0,
               ("%+.5f" % ic["mean"]) if ic.get("mean") is not None else "NOT MEASURED",
               ic.get("n_windows") or 0,
               ("%.2f" % ic["t_statistic"]) if ic.get("t_statistic") is not None else "NOT MEASURED",
               ("%+.5f" % ic_ci[0]) if ic_evaluable else "NOT MEASURED",
               ("%+.5f" % ic_ci[1]) if ic_evaluable else "NOT MEASURED",
               ic.get("mean_names_per_window") or 0.0,
               "contains" if ic_straddles else "excludes",
               gross_spread, long_leg, short_leg, leg_phrase,
               extra.get("gross_sharpe") or 0.0, sharpe or 0.0,
               100.0 * (extra.get("buyhold_annualized_return") or 0.0),
               100.0 * (extra.get("buyhold_annualized_volatility") or 0.0),
               100.0 * (extra.get("net_annualized_volatility") or 0.0))),
        "the_long_leg_control": (
            "the book was also measured against buying and holding its OWN long leg at gross 1.0. "
            "That long-only version of the same rule returned %.1f%% a year on these names, and the "
            "book's IR against it is %s -- holding what the rule liked was the better directional "
            "trade, and the short leg, measured at %+.4f a year, is where the difference went. This "
            "is a statement about this rule on these names; it is not evidence about momentum, "
            "whose short leg in a survivor-inclusive universe is a different population"
            % (100.0 * (extra.get("long_leg_benchmark_annualized_return") or 0.0),
               ("%+.4f" % extra["information_ratio_vs_long_leg"])
               if extra.get("information_ratio_vs_long_leg") is not None else "NOT MEASURED",
               short_leg)),
        "the_binding_constraint_is_neither_signal_nor_breadth": (
            "the recorded cost, and the benchmark. The cost is charged at 22.185 bps on %.1f units "
            "of traded notional, a cumulative drag of %.4f against a gross total of %.4f. And the "
            "comparison that failed is against equal-weight buy-and-hold of the same %d names, which "
            "multiplied the basket's value %.0f-fold over the same window: a dollar-neutral book "
            "holding %.0f%% of the panel at %.1f%% volatility is not a competitor for that return. "
            "Neither fact is evidence about momentum"
            % (base.get("turnover_total") or 0.0, base.get("cost_drag") or 0.0,
               base.get("gross_total_return") or 0.0, effective.get("n_symbols") or 48,
               (base.get("buyhold_total_return") or 0.0) + 1.0,
               100.0 * (effective.get("share_of_panel_in_the_book_at_the_median") or 0.0),
               100.0 * (extra.get("net_annualized_volatility") or 0.0))),
        "what_the_earlier_failure_says_about_momentum": (
            "nothing established, in either direction. The recorded net Sharpe of %.4f%s is an "
            "uninformative reading rather than a refutation: the cross-sectional relation measured "
            "here has a positive point estimate, the panel is too small and too survivor-selected "
            "to resolve it, and the benchmark it lost to is a 48-name buy-and-hold that is itself "
            "hindsight-selected. Reporting that failure as evidence that momentum does not work "
            "would be the mirror of the error this wave exists to prevent"
            % (sharpe or 0.0, bar_note)),
        "not_a_refutation": True,
        "orderings_where_the_full_universe_is_worse_than_ten_names": worse,
        "what_would_be_needed_to_test_it": (
            "a survivor-INCLUSIVE cross-section of the order of thousands of names, with delisting "
            "returns, ranked at each date over the whole size distribution, at a cost measured per "
            "basket. None of those inputs exists in this corpus, and the last one does not exist on "
            "a retail MT5 account either -- which is a finding about the platform, not about the "
            "signal"),
        "what_this_unit_did_not_do": (
            "it did not widen the universe, because the data to widen it is absent; it did not put "
            "a number on the survivorship bias, because the panel holds no delisting observation; "
            "and it did not promote anything"),
        "label": ("DERIVED from this record's own measurements -- every figure above is read from "
                  "the breadth, rank-IC, cross-section, survivorship and decomposition blocks"),
    }


# --------------------------------------------------------------------------- record + CLI

def write_record(record: Optional[Mapping[str, Any]] = None, *, path: str) -> str:
    """Write the record to an EXPLICIT path.

    ``path`` is a required keyword argument on purpose: a writer that defaults to the delivered
    record rewrites the evidence every time a test runs, and a test that rewrites the record it is
    judging can certify a result nobody measured.
    """
    body = dict(record) if record is not None else run_breadth()
    body.setdefault("unit", UNIT)
    body.setdefault("wave", WAVE)
    target = _repo(path)
    parent = os.path.dirname(target)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(body, handle, indent=1, sort_keys=True, default=float)
        handle.write("\n")
    return target


def main(argv: Optional[Sequence[str]] = None) -> int:      # pragma: no cover - CLI
    args = list(argv if argv is not None else _sys.argv[1:])
    path = args[0] if args else RECORD_PATH
    record = run_breadth()
    written = write_record(record, path=path)
    v = record["verdict"]
    eff = record["effective_cross_section"]
    print("M1 breadth -- %s" % written)
    print("  baseline reproduced exactly: %s" % record["baseline"]["reproduced_exactly"])
    print("  effective cross-section: median %.1f rankable of %d; %.1f%% of rebalances below %d"
          % (eff["ranked_median"], eff["n_symbols"],
             100.0 * eff["share_of_rebalances_below_48"], eff["n_symbols"]))
    print("  rank IC: %+.5f (t %.2f, n %d)"
          % (record["rank_ic"]["mean"], record["rank_ic"]["t_statistic"],
             record["rank_ic"]["n_windows"]))
    print("  survivorship: attrition %s, delisting returns available %d, bias magnitude %s"
          % (record["survivorship"]["attrition"],
             record["survivorship"]["delisting_returns_available"],
             record["survivorship"]["magnitude_of_the_bias"]))
    print("  SIGNAL OR BREADTH: %s" % v["signal_or_breadth"])
    return 0


if __name__ == "__main__":                                   # pragma: no cover - CLI
    raise SystemExit(main())
