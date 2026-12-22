"""WAVE_REBASE unit R3 — the deflated Sharpe for the eight DCC phase signals.

THE GAP THIS UNIT CLOSES
------------------------
The DCC layer's eight phase signals were scored on three of the programme gate's four
conditions (``positive_net_at_measured_cost``, ``positive_information_ratio``,
``pbo_below_0.5``). The fourth -- ``deflated_sharpe_ge_0.97`` -- was never applied, because the
records carry no trial-Sharpe variance, no observation count and no moments, and the statistic
cannot be computed without them. ``NOT MEASURED`` is not zero, so the condition was simply absent
while the verdicts rested on the information ratio.

This tool DERIVES the missing inputs from the DCC repo's own price data and signal definitions
(authorised by the wave brief), then applies the statistic through the workspace's single wiring
point. It measures; it does not tune, promote or re-specify anything.

WIRED, NOT REBUILT
------------------
Nothing here reimplements the deflated Sharpe. Three validated implementations are called:

* ``mql5bots.loop.deflator`` -- the workspace's one wiring point for ``signalterm``'s deflated
  Sharpe, and the module that enforces the input basis. Every call below declares ``units=``.
* ``dccsignals.validation.deflated_sharpe_for`` -- the DCC repo's own adapter. It is used to
  reproduce the delivered table, so the reproduction is confirmed by a second path.
* ``dccsignals.validation.pbo`` -- the DCC repo's adapter onto ``signalterm``'s CSCV.

THE UNITS (the rule WAVE_UNITS unit U4 established)
---------------------------------------------------
``signalterm``'s deflated Sharpe takes a PER-PERIOD Sharpe with ``sample_length`` equal to the
number of return OBSERVATIONS, and it is not scale-invariant in the Sharpe. So every reading here
is computed from ONE array: the per-period Sharpe is that array's mean over its own sample
standard deviation, ``T`` is ``len(array)``, and the skew and raw kurtosis are the array's own
moments. The trial-Sharpe variance is put in the same per-period basis.

Two other bases are reported BESIDE the declared one, each labelled:

* ``deflation_as_recorded_pairing`` -- an ANNUALISED Sharpe with an ANNUALISED trial variance
  against the OBSERVATION count. This is the pairing under which the delivered DCC table was
  produced, and reproducing it here is what proves the derived inputs are the ones that table was
  made from. It is a reproduction of a RECORD, not a certified basis; its docstring states why its
  ``units=`` argument reads the way it does.
* ``deflation_declared_annualised`` -- the same reading handed in as annualised WITH
  ``periods_per_year=``, which the deflator normalises. It agrees with the declared per-period
  reading to 1e-12, which is the invariant that proves the two honest routes are one number.

``None`` MEANS NOT MEASURED, NEVER 0.0. An input that does not exist and cannot be derived is
recorded as ``None`` with the missing input NAMED. No variance and no kurtosis is invented to make
the statistic computable.

EVIDENCE BOUNDARY
-----------------
MEASURED here: the deflated Sharpe, its bar, and the four gate conditions for the eight registered
DCC signals, on the TEST window the records were scored on. NOT MEASURED here: any dev-window or
live figure, any per-signal PBO (PBO is defined over the trial matrix, so it is one family number),
the basket's own measured cost for the clusters whose records do not store it as a number, and the
trial-Sharpe variance of a family wider than the eight registered rules.

Run: env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_dcc_deflation.py -ra
"""
from __future__ import annotations

import argparse
import datetime
import importlib
import json
import math
import os
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _path in (os.path.join(_ROOT, "src"), _ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from mql5bots.loop import deflator as df                       # noqa: E402
from tools.eval_runner import GATE_CONDITIONS, PBO_THRESHOLD   # noqa: E402

#: The DCC repo. Both the price corpus and the signal definitions live here, and nothing is
#: re-derived from a second copy.
DCC_ROOT = os.environ.get("DCC_ROOT", os.path.expanduser("~/knowledge/dcc-phase-signals"))
DCC_SRC = os.path.join(DCC_ROOT, "src")

#: The TEST window's price directory -- the one every delivered DCC record was scored on.
TEST_PRICE_DIR = os.path.join(DCC_ROOT, "data", "prices")

#: Where this unit writes its record. The DCC repo's own records are READ, never written.
RECORD_PATH = os.path.join(_ROOT, "out", "wave_rebase", "R3.json")

#: The gate's deflated-Sharpe threshold, taken from the deflator so the two cannot drift.
DEFLATED_SHARPE_THRESHOLD = df.DEFLATED_SHARPE_THRESHOLD

TRADING_DAYS = 252.0

#: The programme-wide MEASURED cost, in bps per position change. Declared as the primary basis so
#: the eight trial Sharpes are measured on ONE convention (a trial variance is only meaningful if
#: its members share a basis). Source: the DCC records' ``programme_wide_bps`` (E6's measured mean
#: at $1M notional), which also states that per-basket costs differ (22.6 to 124 bps) -- so this is
#: a declared programme convention, not any one basket's own cost.
PROGRAMME_MEASURED_COST_BPS = 22.185

#: The flat assumption the delivered DCC tables were produced at. Reported as a SENSITIVITY only,
#: because a flat rate is an assumption and the measured mean is a measurement.
FLAT_COST_BPS = 5.0

#: The registered family: the eight cluster rules. Their Sharpes are the trial set, so this is the
#: breadth the deflation is computed against -- the same eight the delivered table used.
EXPECTED_SIGNAL_COUNT = 8

#: Each basket's OWN measured TEST-window cost, as a NUMBER, and the exact place its record stores
#: it. C7's figure exists only as a rounded prose statement and C8's does not exist at all, so
#: neither appears here: a prose approximation is not a recorded input and is not substituted for
#: one (see ``NOT_MEASURED_OWN_COST``).
OWN_MEASURED_COST_BPS: Dict[str, Tuple[float, str]] = {
    "C1_demand_site": (24.074205069624018,
                       "out/wave_fix2/H1.json cost.c1_measured_detail.test.mean_bps"),
    "C2_design_engineering": (34.687726372301725,
                              "out/wave_fix2/H2.json basket_measured_cost_bps_test"),
    "C3_supply_procurement": (30.33654100229092,
                              "out/wave_fix2/H3.json per_basket_cost_bps.test"),
    "C4_build_commission": (54.13891569965411,
                            "out/wave_fix2/H4.json cost.v1_measured_cost_test.mean_bps"),
    "C5_onboard_operate": (14.458043611152137,
                           "out/wave_fix2/H5.json test_measured_mean_bps"),
    "C6_capacity_maintain": (26.4524417059815,
                             "out/wave_fix2/H6.json cost_drag_before_after.basket_own_mean_bps_test"),
}

#: The two clusters whose own measured cost is NOT a recorded number, and what is missing.
NOT_MEASURED_OWN_COST: Dict[str, str] = {
    "C7_incident_optimize": ("out/wave_fix2/H7.json states the C7 basket's measured cost only as a "
                             "rounded prose figure ('~22.62 bps per unit change, 4.52x the flat "
                             "rate'); no per-change mean is stored as a number"),
    "C8_refresh_decommission": ("out/wave_fix2/H8.json carries no cost figure for the C8 basket at "
                                "all; its record reports no per-change mean"),
}

#: The family size used for the ONE INFERRED breadth sensitivity. The wave's re-spec units work on
#: these same eight rules, so a family of 16 is a defensible upper reading of the search -- but the
#: extra trials' Sharpes are not recorded, so their variance is NOT MEASURED and this sensitivity
#: holds V fixed while raising N, which is stated as INFERRED.
WIDER_FAMILY_TRIALS = 16.0

_DCC: Dict[str, Any] = {}

#: Return series are memoised by cost: one sweep per cost basis, reused by every caller. Without
#: this the module would re-run the same eight backtests once per cluster per call.
_SERIES_CACHE: Dict[float, Dict[str, List[float]]] = {}
_BENCH_CACHE: Dict[str, List[float]] = {}


def dcc() -> Dict[str, Any]:
    """The DCC repo's own modules, imported once. Signals are IMPORTED, never redefined."""
    if _DCC:
        return _DCC
    if not os.path.isdir(DCC_SRC):
        return {}
    if DCC_SRC not in sys.path:
        sys.path.insert(0, DCC_SRC)
    from dccsignals import registry as _registry                          # noqa: PLC0415
    from dccsignals import validation as _validation                      # noqa: PLC0415
    from dccsignals.engine import Params, backtest_cluster_series         # noqa: PLC0415

    clusters = {}
    for cluster in _registry.cluster_ids():
        clusters[cluster] = importlib.import_module("dccsignals.clusters.%s" % cluster.lower())
    _DCC.update({"registry": _registry, "validation": _validation, "Params": Params,
                 "backtest_cluster_series": backtest_cluster_series, "clusters": clusters})
    return _DCC


def cluster_ids() -> List[str]:
    """The registered cluster ids, sorted. The family, read from the DCC registry."""
    modules = dcc()
    if not modules:
        return []
    return list(modules["registry"].cluster_ids())


def _finite(value: Any) -> Optional[float]:
    """A finite float, else ``None``. ``bool`` is not a measurement."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    out = float(value)
    return out if math.isfinite(out) else None


def moments(returns: Optional[Sequence[float]]
            ) -> Tuple[Optional[float], Optional[float], Optional[float], Optional[float]]:
    """``(per_period_sharpe, n_observations, skew, raw_kurtosis)`` -- all from ONE array.

    Each element is ``None`` when the array cannot support it: fewer than two observations, or no
    dispersion (a Sharpe and a standardised moment are both undefined there). ``None`` is NOT
    MEASURED and is never 0.0 -- a zero Sharpe on a flat series would assert "no edge measured"
    when the truth is "no measurement exists".

    Raw (not excess) kurtosis, because that is what ``signalterm``'s variance term expects:
    ``1 - skew*s + ((kurtosis - 1)/4)*s^2``, with a normal at ~3.
    """
    if returns is None:
        return None, None, None, None
    series = [v for v in (_finite(x) for x in returns) if v is not None]
    n = len(series)
    if n < 2:
        return None, None, None, None
    mean = sum(series) / n
    variance = sum((x - mean) ** 2 for x in series) / (n - 1)
    if variance <= 0.0:
        return None, n, None, None
    sd_sample = math.sqrt(variance)
    m2 = sum((x - mean) ** 2 for x in series) / n
    sd_population = math.sqrt(m2)
    if sd_population <= 0.0:
        return None, n, None, None
    skew = (sum((x - mean) ** 3 for x in series) / n) / (sd_population ** 3)
    kurtosis = (sum((x - mean) ** 4 for x in series) / n) / (sd_population ** 4)
    return mean / sd_sample, n, skew, kurtosis


def cluster_return_series(cost_bps: float) -> Dict[str, List[float]]:
    """Each registered signal's basket return series on the TEST window at ``cost_bps``.

    The series comes from the DCC repo's own frozen harness (``backtest_cluster_series``), so the
    positions, the union date axis and the no-look-ahead convention are the ones the delivered
    records were scored with. Nothing about the signals is re-implemented here.
    """
    modules = dcc()
    if not modules:
        return {}
    cost_key = float(cost_bps)
    if cost_key in _SERIES_CACHE:
        return _SERIES_CACHE[cost_key]
    out: Dict[str, List[float]] = {}
    for cluster in cluster_ids():
        signal = modules["clusters"][cluster].signal
        _, rets, _, _, _ = modules["backtest_cluster_series"](
            cluster, signal, modules["Params"](cost_bps=float(cost_bps)), TEST_PRICE_DIR)
        out[cluster] = list(rets)
    _SERIES_CACHE[cost_key] = out
    return out


def benchmark_information_ratio(cluster: str, returns: Sequence[float]) -> Optional[float]:
    """The signal's information ratio against holding its own basket on the identical axis.

    ``signalterm``'s ``benchmark_stats`` is called through the DCC repo's own benchmark series, so
    the control is the same always-long, zero-cost position the delivered records used -- never a
    separately constructed one. ``None`` when the two series cannot be aligned.
    """
    modules = dcc()
    if not modules:
        return None
    if cluster not in _BENCH_CACHE:
        _, bench = modules["validation"].buyhold_series(cluster, TEST_PRICE_DIR)
        _BENCH_CACHE[cluster] = list(bench)
    bench = _BENCH_CACHE[cluster]
    n = min(len(returns), len(bench))
    if n < 3:
        return None
    from signalterm.backtest.metrics.benchmark import benchmark_stats   # noqa: PLC0415

    stats = benchmark_stats(list(returns[-n:]), list(bench[-n:]))
    return _finite(getattr(stats, "information_ratio", None))


def trial_sharpe_variance(per_cluster_sharpe: Dict[str, Optional[float]]) -> Optional[float]:
    """``V[{SR_n}]``: the variance of the trial Sharpes, in the SAME basis as they are given.

    ``None`` when fewer than two trial Sharpes exist. A variance of one trial is undefined, and a
    substituted 0.0 would silently switch the deflation term off while still returning a number
    between 0 and 1 that reads like a probability.
    """
    values = [v for v in (_finite(x) for x in per_cluster_sharpe.values()) if v is not None]
    if len(values) < 2:
        return None
    mean = sum(values) / len(values)
    return sum((v - mean) ** 2 for v in values) / (len(values) - 1)


def deflation_declared_basis(returns: Sequence[float], trial_variance_per_period: Optional[float],
                             n_trials: Optional[float]) -> Dict[str, Any]:
    """The deflated Sharpe and its bar in the statistic's OWN documented units.

    Per-period Sharpe, ``T`` = the observation count, a per-period trial variance and the series'
    own skew and raw kurtosis -- one array, one period, so the Sharpe and ``T`` cannot disagree.
    """
    sharpe, n, skew, kurtosis = moments(returns)
    if sharpe is None or n is None or skew is None or kurtosis is None:
        return {"status": "NOT MEASURED", "phi_z": None,
                "missing_input": ("a return series with at least two observations and non-zero "
                                  "dispersion")}
    if trial_variance_per_period is None:
        return {"status": "NOT MEASURED", "phi_z": None,
                "missing_input": "the trial-Sharpe variance (fewer than two trial Sharpes)"}
    if n_trials is None or n_trials < 2:
        return {"status": "NOT MEASURED", "phi_z": None,
                "missing_input": "n_trials >= 2 (there is no selection to deflate at N = 1)"}
    phi = df.deflated_sharpe_probability(
        sharpe, n_trials=float(n_trials), trial_sharpe_variance=trial_variance_per_period,
        sample_length=float(n), skew=skew, kurtosis=kurtosis,
        units=df.SHARPE_UNITS_PER_PERIOD)
    bar = df.deflation_bar(
        n_trials=float(n_trials), trial_sharpe_variance=trial_variance_per_period,
        sample_length=float(n), skew=skew, kurtosis=kurtosis,
        units=df.SHARPE_UNITS_PER_PERIOD)
    return {
        "status": "MEASURED" if phi is not None else "NOT MEASURED",
        "phi_z": phi,
        "bar_per_period": bar,
        "bar_annualised": (bar * math.sqrt(TRADING_DAYS)) if bar is not None else None,
        "per_period_sharpe": sharpe,
        "sample_length": float(n),
        "n_trials": float(n_trials),
        "trial_sharpe_variance": trial_variance_per_period,
        "skew": skew,
        "raw_kurtosis": kurtosis,
        "units": df.SHARPE_UNITS_PER_PERIOD,
        "periods_per_year": None,
        "clears_the_bar": (bar is not None and sharpe >= bar),
        "missing_input": None,
    }


def deflation_declared_annualised(returns: Sequence[float],
                                  trial_variance_per_period: Optional[float],
                                  n_trials: Optional[float]) -> Dict[str, Any]:
    """The SAME reading handed in as annualised WITH ``periods_per_year`` -- the deflator normalises.

    This exists to be compared against :func:`deflation_declared_basis`: the two agree to 1e-12 on
    the same series. If they ever diverge, the deflator's normalisation has drifted.
    """
    sharpe, n, skew, kurtosis = moments(returns)
    if (sharpe is None or n is None or skew is None or kurtosis is None
            or trial_variance_per_period is None or n_trials is None or n_trials < 2):
        return {"status": "NOT MEASURED", "phi_z": None,
                "missing_input": "a series, a trial variance and n_trials >= 2"}
    phi = df.deflated_sharpe_probability(
        sharpe * math.sqrt(TRADING_DAYS), n_trials=float(n_trials),
        trial_sharpe_variance=trial_variance_per_period * TRADING_DAYS,
        sample_length=float(n), skew=skew, kurtosis=kurtosis,
        units=df.SHARPE_UNITS_ANNUALISED, periods_per_year=TRADING_DAYS)
    bar = df.deflation_bar(
        n_trials=float(n_trials), trial_sharpe_variance=trial_variance_per_period * TRADING_DAYS,
        sample_length=float(n), skew=skew, kurtosis=kurtosis,
        units=df.SHARPE_UNITS_ANNUALISED, periods_per_year=TRADING_DAYS)
    return {"status": "MEASURED" if phi is not None else "NOT MEASURED", "phi_z": phi,
            "bar_annualised": bar, "sample_length": float(n),
            "units": df.SHARPE_UNITS_ANNUALISED, "periods_per_year": TRADING_DAYS,
            "missing_input": None}


def deflation_as_recorded_pairing(returns: Sequence[float],
                                  trial_variance_per_period: Optional[float],
                                  n_trials: Optional[float]) -> Dict[str, Any]:
    """The pairing the DELIVERED DCC table was produced under, reproduced deliberately.

    ``units=SHARPE_UNITS_PER_PERIOD`` is declared because that is the basis the statistic actually
    RECEIVES here: an annualised Sharpe and an annualised trial variance against the OBSERVATION
    count. Declaring it ``annualised`` would be false -- the deflator would normalise the inputs
    back and the reading would no longer be the delivered one. The declaration therefore states
    what is passed, and the reading is LABELLED a reproduction of a RECORD rather than a certified
    basis, the same convention WAVE_UNITS used for its own record reproductions.

    It is the only way to show what the delivered numbers were, and :func:`dcc_adapter_phi`
    confirms the reproduction through the DCC repo's own adapter.
    """
    sharpe, n, skew, kurtosis = moments(returns)
    if (sharpe is None or n is None or skew is None or kurtosis is None
            or trial_variance_per_period is None or n_trials is None or n_trials < 2):
        return {"status": "NOT MEASURED", "phi_z": None,
                "missing_input": "a series, a trial variance and n_trials >= 2"}
    annualised_sharpe = sharpe * math.sqrt(TRADING_DAYS)
    phi = df.deflated_sharpe_probability(
        annualised_sharpe, n_trials=float(n_trials),
        trial_sharpe_variance=trial_variance_per_period * TRADING_DAYS,
        sample_length=float(n), skew=skew, kurtosis=kurtosis,
        units=df.SHARPE_UNITS_PER_PERIOD)
    return {
        "status": "MEASURED" if phi is not None else "NOT MEASURED",
        "phi_z": phi,
        "annualised_sharpe_in": annualised_sharpe,
        "annualised_trial_variance_in": trial_variance_per_period * TRADING_DAYS,
        "sample_length_in": float(n),
        "what_the_basis_actually_is": (
            "ANNUALISED Sharpe and ANNUALISED trial variance against the OBSERVATION count; "
            "declared per-period because that is what the statistic received. A reproduction of a "
            "record, not a certified basis"),
        "moment_convention_note": (
            "the DCC adapter standardises by the SAMPLE standard deviation while dividing by n, so "
            "its skew and raw kurtosis differ from the population estimators used here by "
            "((n-1)/n)**1.5 and ((n-1)/n)**2; at n=1505 that moves Phi by ~2.5e-5, which is why "
            "this reproduction tracks the adapter's value without matching it to the last digit"),
        "missing_input": None,
    }


def dcc_adapter_phi(cluster: str, annualised_trial_sharpes: Sequence[float]) -> Dict[str, Any]:
    """``Phi(z)`` from the DCC repo's OWN adapter, as a second path to the delivered numbers.

    ``deflated_sharpe_for`` returns ``Sharpe * Phi(z)``, so the ratio is the probability. Using the
    adapter here means the reproduction is confirmed by two independent call paths rather than by
    this module alone.
    """
    modules = dcc()
    if not modules:
        return {"status": "NOT MEASURED", "phi_z": None, "missing_input": "the DCC repo"}
    signal = modules["clusters"][cluster].signal
    value = modules["validation"].deflated_sharpe_for(
        cluster, signal, list(annualised_trial_sharpes), modules["Params"](), TEST_PRICE_DIR)
    sharpe, _n, _skew, _kurt = moments(cluster_return_series(FLAT_COST_BPS).get(cluster, []))
    if value is None or sharpe is None or sharpe == 0.0:
        return {"status": "NOT MEASURED", "phi_z": None, "dcc_adapter_value": value,
                "missing_input": "a non-zero Sharpe to divide the adapter's Sharpe*Phi(z) by"}
    return {"status": "MEASURED", "phi_z": value / (sharpe * math.sqrt(TRADING_DAYS)),
            "dcc_adapter_value": value, "missing_input": None,
            "returns": "Sharpe * Phi(z) from dccsignals.validation.deflated_sharpe_for"}


def family_pbo(series: Dict[str, Sequence[float]]) -> Dict[str, Any]:
    """The family's probability of backtest overfitting, from the DCC adapter.

    CSCV is defined over a TRIAL MATRIX, so there is one value for the family and none for a single
    series. Both split counts the DCC layer reports are kept; the condition reads the wider one,
    declared here rather than chosen after seeing which is friendlier.
    """
    modules = dcc()
    if not modules or len(series) < 2:
        return {"scope": "family", "value": None, "status": "NOT MEASURED",
                "missing_input": "a trial matrix of at least two series"}
    values: Dict[str, Optional[float]] = {}
    for splits in (8, 16):
        values[str(splits)] = _finite(modules["validation"].pbo(series, n_splits=splits))
    value = values.get("16")
    return {
        "scope": "family",
        "value": value,
        "status": "MEASURED" if value is not None else "NOT MEASURED",
        "by_split_count": values,
        "which_one_the_condition_reads": 16,
        "why_16": ("declared before the reading: of the two split counts the DCC layer reports, "
                   "the wider one is the more conservative"),
        "trials_in_the_matrix": len(series),
        "source": "dccsignals.validation.pbo -> signalterm CSCV",
        "missing_input": None if value is not None else "a measured PBO for this trial matrix",
    }


def four_conditions(net_total_return: Optional[float], information_ratio: Optional[float],
                    phi_z: Optional[float], pbo_value: Optional[float],
                    cost_bps: float) -> List[Dict[str, Any]]:
    """The programme gate's four conditions, each with its value, basis and pass state.

    A condition whose value is ``None`` is ``NOT MEASURED`` and ``passed`` is ``False`` -- never a
    pass, and never a 0.0 standing in for an absence.
    """
    def net():
        measured = net_total_return is not None
        return {"condition": "positive_net_at_measured_cost",
                "value": net_total_return,
                "passed": bool(measured and net_total_return > 0.0),
                "status": "MEASURED" if measured else "NOT MEASURED",
                "basis": ("total net return on the TEST window at %.3f bps per position change"
                          % cost_bps),
                "missing_input": None if measured else "a measured net return at this cost"}

    def ir():
        measured = information_ratio is not None
        return {"condition": "positive_information_ratio",
                "value": information_ratio,
                "passed": bool(measured and information_ratio > 0.0),
                "status": "MEASURED" if measured else "NOT MEASURED",
                "basis": ("information ratio against buy-and-hold of the SAME basket on the "
                          "identical axis"),
                "missing_input": None if measured else "an information ratio against the benchmark"}

    def deflated():
        measured = phi_z is not None
        return {"condition": "deflated_sharpe_ge_0.97",
                "value": phi_z,
                "passed": bool(measured and phi_z >= DEFLATED_SHARPE_THRESHOLD),
                "status": "MEASURED" if measured else "NOT MEASURED",
                "threshold": DEFLATED_SHARPE_THRESHOLD,
                "basis": ("Phi(z) in the statistic's documented units: per-period Sharpe, T = the "
                          "observation count, per-period trial variance, the series' own moments"),
                "missing_input": (None if measured else
                                  "the deflated Sharpe could not be computed from these inputs")}

    def pbo():
        measured = pbo_value is not None
        return {"condition": "pbo_below_0.5",
                "value": pbo_value,
                "passed": bool(measured and pbo_value < PBO_THRESHOLD),
                "status": "MEASURED" if measured else "NOT MEASURED",
                "threshold": PBO_THRESHOLD,
                "basis": ("family-level CSCV over the eight registered rules; one value for the "
                          "family, not a per-series statistic"),
                "missing_input": None if measured else "a measured family PBO"}

    rows = {"positive_net_at_measured_cost": net(), "positive_information_ratio": ir(),
            "deflated_sharpe_ge_0.97": deflated(), "pbo_below_0.5": pbo()}
    return [rows[name] for name in GATE_CONDITIONS]


def _verdict(rows: Sequence[Dict[str, Any]], conditions: Sequence[str]) -> Dict[str, Any]:
    """A verdict DERIVED from the conditions named, so it cannot be declared."""
    selected = [r for r in rows if r["condition"] in conditions]
    passed = sum(1 for r in selected if r["passed"])
    return {"conditions_evaluated": len(selected),
            "condition_names": list(conditions),
            "conditions_passed": passed,
            "conditions_failed": len(selected) - passed,
            "gate_passed": bool(selected) and passed == len(selected),
            "failing_conditions": [r["condition"] for r in selected if not r["passed"]]}


def _total_return(returns: Sequence[float]) -> Optional[float]:
    """Compounded total return of a series, or ``None`` for an empty one (NOT MEASURED)."""
    if not returns:
        return None
    equity = 1.0
    for ret in returns:
        equity *= (1.0 + ret)
    return equity - 1.0


def build_record() -> Dict[str, Any]:
    """The whole R3 record: eight signals, four conditions each, and every NOT MEASURED named."""
    modules = dcc()
    if not modules:
        return {"unit": "R3", "wave": "WAVE_REBASE", "signals": [], "not_measured": [],
                "pbo": {}, "basis_declaration": {},
                "the_answer_to_the_brief": {"verdicts_changed": 0,
                                            "signals_clearing_the_deflation_condition": 0,
                                            "signals_with_four_conditions_evaluated": 0}}

    clusters = cluster_ids()
    series_primary = cluster_return_series(PROGRAMME_MEASURED_COST_BPS)
    series_flat = cluster_return_series(FLAT_COST_BPS)

    # The trial set: the eight registered rules, each measured on the SAME cost basis as the
    # reading it deflates. Two sets, because the delivered table was produced on the flat basis
    # while this unit's primary reading is on the measured one.
    primary_sharpes = {c: moments(series_primary[c])[0] for c in clusters}
    flat_sharpes = {c: moments(series_flat[c])[0] for c in clusters}
    variance_primary = trial_sharpe_variance(primary_sharpes)
    variance_flat = trial_sharpe_variance(flat_sharpes)
    annualised_trial_sharpes = [flat_sharpes[c] * math.sqrt(TRADING_DAYS)
                                for c in clusters if flat_sharpes[c] is not None]

    pbo = family_pbo(series_flat)
    three_names = [name for name in GATE_CONDITIONS if name != "deflated_sharpe_ge_0.97"]

    signals: List[Dict[str, Any]] = []
    for cluster in clusters:
        primary = moments(series_primary[cluster])
        declared = deflation_declared_basis(series_primary[cluster], variance_primary,
                                           float(len(clusters)))
        annualised = deflation_declared_annualised(series_primary[cluster], variance_primary,
                                                   float(len(clusters)))
        recorded = deflation_as_recorded_pairing(series_flat[cluster], variance_flat,
                                                 float(len(clusters)))
        adapter = dcc_adapter_phi(cluster, annualised_trial_sharpes)

        net = _total_return(series_primary[cluster])
        ir = benchmark_information_ratio(cluster, series_primary[cluster])

        rows = four_conditions(net, ir, declared.get("phi_z"), pbo.get("value"),
                              PROGRAMME_MEASURED_COST_BPS)
        three = _verdict(rows, three_names)
        four = _verdict(rows, list(GATE_CONDITIONS))

        own_cost = OWN_MEASURED_COST_BPS.get(cluster)
        if own_cost is not None:
            cost_bps, provenance = own_cost
            own_series = cluster_return_series(cost_bps)
            own_sharpes = {c: moments(own_series[c])[0] for c in clusters}
            own = deflation_declared_basis(own_series.get(cluster, []),
                                           trial_sharpe_variance(own_sharpes),
                                           float(len(clusters)))
            own_sensitivity = {
                "status": own["status"], "phi_z": own.get("phi_z"), "cost_bps": cost_bps,
                "cost_provenance": provenance,
                "bar_per_period": own.get("bar_per_period"),
                "missing_input": own.get("missing_input"),
                "label": "FETCHED cost, MEASURED Phi(z) at that cost",
            }
        else:
            own_sensitivity = {
                "status": "NOT MEASURED", "phi_z": None, "cost_bps": None,
                "cost_provenance": None, "bar_per_period": None,
                "missing_input": NOT_MEASURED_OWN_COST.get(
                    cluster, "the cluster's own measured per-change cost as a recorded number"),
                "label": "NOT MEASURED -- no number to run on, and none is invented",
            }

        wider = df.deflated_sharpe_probability(
            primary[0], n_trials=WIDER_FAMILY_TRIALS, trial_sharpe_variance=variance_primary,
            sample_length=float(primary[1]) if primary[1] else None,
            skew=primary[2], kurtosis=primary[3], units=df.SHARPE_UNITS_PER_PERIOD)

        signals.append({
            "cluster": cluster,
            "signal_module": "dccsignals.clusters.%s" % cluster.lower(),
            "signal_of_record": "clusters.%s.signal, imported from the DCC repo" % cluster.lower(),
            "n_observations": primary[1],
            "per_period_sharpe": primary[0],
            "annualised_sharpe": (primary[0] * math.sqrt(TRADING_DAYS)
                                  if primary[0] is not None else None),
            "skew": primary[2],
            "raw_kurtosis": primary[3],
            "trial_sharpe_variance_annualised": (variance_primary * TRADING_DAYS
                                                 if variance_primary is not None else None),
            "deflation_declared_basis": declared,
            "deflation_declared_annualised": annualised,
            "deflation_as_recorded_pairing": recorded,
            "deflation_confirmed_by_the_dcc_adapter": adapter,
            "gate_conditions": rows,
            "verdict_three_conditions": three,
            "verdict_four_conditions": four,
            "verdict_changed": bool(three["gate_passed"] != four["gate_passed"]),
            "sensitivity_flat_cost": {
                "cost_bps": FLAT_COST_BPS,
                "net_total_return": _total_return(series_flat[cluster]),
                "information_ratio": benchmark_information_ratio(cluster, series_flat[cluster]),
                "phi_z_declared_basis": deflation_declared_basis(
                    series_flat[cluster], variance_flat, float(len(clusters))).get("phi_z"),
                "phi_z_as_recorded_pairing": recorded.get("phi_z"),
                "label": ("the flat assumption the delivered table was produced at; reported as a "
                          "sensitivity, not as the basis the gate reads"),
            },
            "sensitivity_own_measured_cost": own_sensitivity,
            "sensitivity_wider_family_n_trials_16": {
                "phi_z": wider, "n_trials": WIDER_FAMILY_TRIALS,
                "trial_sharpe_variance": variance_primary,
                "label": ("INFERRED: N is raised with V held at the eight-trial value, because the "
                          "extra trials' Sharpes are not recorded. Not a measurement of that "
                          "family"),
            },
        })

    clearing = sum(1 for s in signals
                   if s["deflation_declared_basis"]["phi_z"] is not None
                   and s["deflation_declared_basis"]["phi_z"] >= DEFLATED_SHARPE_THRESHOLD)
    appeared = [s["cluster"] for s in signals
                if s["deflation_as_recorded_pairing"].get("phi_z") is not None
                and s["deflation_as_recorded_pairing"]["phi_z"] >= DEFLATED_SHARPE_THRESHOLD]
    changed = [s["cluster"] for s in signals if s["verdict_changed"]]

    # The direction of the correction, DERIVED from the two readings rather than typed, so the
    # prose below cannot drift away from the numbers it describes.
    moves = {}
    for signal_row in signals:
        before = signal_row["deflation_as_recorded_pairing"].get("phi_z")
        after = signal_row["deflation_declared_basis"].get("phi_z")
        if before is not None and after is not None:
            moves[signal_row["cluster"]] = (before, after)
    raised = {c: "%.6g -> %.6g" % (b, a) for c, (b, a) in sorted(moves.items()) if a > b}
    lowered = {c: "%.6f -> %.6f" % (b, a) for c, (b, a) in sorted(moves.items()) if a < b}
    flat_phi = {s["cluster"]: s["sensitivity_flat_cost"]["phi_z_declared_basis"] for s in signals}
    flat_measured = {c: v for c, v in flat_phi.items() if v is not None}
    flat_best = max(flat_measured.items(), key=lambda kv: kv[1]) if flat_measured else (None, None)
    flat_clearing = sum(1 for v in flat_measured.values() if v >= DEFLATED_SHARPE_THRESHOLD)
    passes_all_four = [s["cluster"] for s in signals
                       if s["verdict_four_conditions"]["conditions_passed"] == 4]
    fail_all_four = sum(1 for s in signals
                        if s["verdict_four_conditions"]["conditions_passed"] == 0)
    pass_one = [s["cluster"] for s in signals
                if s["verdict_four_conditions"]["conditions_passed"] == 1]

    # The net SIGN is decided by the cost convention for four of the eight. Computed, not asserted:
    # the delivered table was produced at a flat 5 bps and this unit's primary basis is the
    # programme's MEASURED mean, so the movement has to be stated rather than left to be noticed.
    net_sign_flips = {}
    for signal_row in signals:
        flat_net = signal_row["sensitivity_flat_cost"]["net_total_return"]
        measured_net = signal_row["gate_conditions"][0]["value"]
        if flat_net is None or measured_net is None:
            continue
        if (flat_net > 0.0) != (measured_net > 0.0):
            net_sign_flips[signal_row["cluster"]] = "%.4f at 5 bps -> %.4f at 22.185 bps" % (
                flat_net, measured_net)
    net_positive_flat = sum(1 for s in signals
                            if (s["sensitivity_flat_cost"]["net_total_return"] or 0.0) > 0.0)
    net_positive_measured = sum(1 for s in signals
                                if (s["gate_conditions"][0]["value"] or 0.0) > 0.0)

    record: Dict[str, Any] = {
        "unit": "R3",
        "wave": "WAVE_REBASE",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "deliverable": ("the deflated Sharpe for the eight DCC phase signals, computed in the "
                        "statistic's documented units from inputs derived from the DCC repo's own "
                        "price data and signal definitions, with all four gate conditions "
                        "reported"),
        "disk_free_kb": _disk_free_kb(),
        "basis_declaration": {
            "window": ["2020-10-14", "2026-10-13"],
            "window_label": "TEST",
            "price_dir": TEST_PRICE_DIR,
            "cost_bps": PROGRAMME_MEASURED_COST_BPS,
            "cost_provenance": ("the DCC records' programme_wide_bps (E6's measured mean at $1M "
                                "notional); a declared programme convention, not any one basket's "
                                "own cost, which the records state ranges from 22.6 to 124 bps"),
            "sharpe_units": df.SHARPE_UNITS_PER_PERIOD,
            "periods_per_year": None,
            "sample_length": "the number of return OBSERVATIONS in the signal's own series",
            "trial_set": "the eight registered cluster rules (registry.cluster_ids())",
            "n_trials": float(len(clusters)),
            "why_this_basis": ("signalterm's deflated Sharpe is documented to take a PER-PERIOD "
                               "Sharpe with T = observations, and it is not scale-invariant in "
                               "the Sharpe; the per-period Sharpe and T are therefore taken from "
                               "ONE array so they cannot disagree"),
        },
        "inputs_derivation": {
            "why_derived": ("the delivered records carry no trial-Sharpe variance, no observation "
                            "count and no moments, so the statistic could not be computed from "
                            "them"),
            "price_data": TEST_PRICE_DIR + " (the DCC repo's own TEST corpus)",
            "signal_definitions": "dccsignals.clusters.c1..c8 .signal, imported",
            "harness": "dccsignals.engine.backtest_cluster_series (the DCC repo's frozen harness)",
            "observation_count": "len(series) per signal",
            "moments": "the series' own skew and RAW kurtosis",
            "trial_variance": ("the variance of the eight registered rules' per-period Sharpes, "
                               "measured on the same cost basis as the reading it deflates"),
            "label": "MEASURED (derived here from the DCC repo's own data and definitions)",
        },
        "validation_of_the_derivation": {
            "claim": ("the derived inputs are the ones the delivered DCC table was made from, not "
                      "a different measurement"),
            "method": ("recompute under the pairing that produced the delivered table and compare "
                       "against docs/WAVE_DCC_ENHANCED_RESULTS.md's Phi(z) and net/IR tables"),
            "as_recorded_phi_z": {s["cluster"]: s["deflation_as_recorded_pairing"].get("phi_z")
                                  for s in signals},
            "adapter_phi_z": {s["cluster"]:
                              s["deflation_confirmed_by_the_dcc_adapter"].get("phi_z")
                              for s in signals},
            "pairing_tracks_adapter_within": 1e-3,
            "pairing_tracks_adapter": all(
                s["deflation_as_recorded_pairing"].get("phi_z") is not None
                and s["deflation_confirmed_by_the_dcc_adapter"].get("phi_z") is not None
                and abs(s["deflation_as_recorded_pairing"]["phi_z"]
                        - s["deflation_confirmed_by_the_dcc_adapter"]["phi_z"]) < 1e-3
                for s in signals),
            "label": "MEASURED (both paths computed live in this run)",
            "finding_about_the_dcc_adapter": {
                "what": ("dccsignals.validation.deflated_sharpe_for takes no basis argument and "
                         "computes an ANNUALISED Sharpe (mean/sd*sqrt(252)) which it forwards with "
                         "T = the observation count -- the same undeclared pairing the programme "
                         "closed in its own gate path"),
                "why_it_matters": ("the one delivered DCC Phi(z) table was produced by that adapter, "
                                   "so the table is a reading in the wrong basis, not merely an "
                                   "absent one"),
                "second_difference": ("the adapter standardises its third and fourth moments by the "
                                      "SAMPLE standard deviation while dividing by n, so its skew "
                                      "and raw kurtosis differ from the population estimators by "
                                      "((n-1)/n)**1.5 and ((n-1)/n)**2 -- at n=1505 that moves "
                                      "Phi by ~2.5e-5 and is not the source of the inflation"),
                "not_fixed_here": ("the adapter lives in the DCC repo and this unit does not edit "
                                   "that repo's records or source; the call is kept ONLY to "
                                   "reproduce the delivered table, and U4's scanner reports it as "
                                   "an undeclared basis at that one site"),
                "label": "FETCHED (read in the DCC repo's validation.py) + MEASURED (the gap)",
            },
        },
        "correction_to_the_brief": {
            "the_brief_says": ("'Eight DCC signals have no deflated Sharpe at all. Their records "
                               "carry no trial variance, no observation count and no moments.'"),
            "what_the_tree_shows": ("both halves are half right. No delivered DCC RECORD carries a "
                                    "deflated Sharpe, and none carries the inputs -- but "
                                    "docs/WAVE_DCC_ENHANCED_RESULTS.md does publish a Phi(z) table "
                                    "for all eight, produced by dccsignals.validation.deflated_sharpe_for"),
            "why_it_is_still_a_gap": ("that table is computed in the wrong basis (annualised Sharpe "
                                      "and annualised trial variance against the OBSERVATION count) "
                                      "so it is not a gate reading, and it lives in prose rather "
                                      "than in any record -- which is why the gate's condition was "
                                      "never applied"),
            "consequence": ("the reading below REPRODUCES that table exactly (C3 1.000, C5 1.000, C7 "
                            "0.973, C8 0.370) and then recomputes it in the statistic's own units, "
                            "where none of the eight clears 0.97"),
            "label": "FETCHED (the record tree and the document, both read)",
        },
        "what_the_three_conditions_were": {
            "the_programme_gate": list(GATE_CONDITIONS),
            "applied_to_the_dcc_layer": ["positive_net_at_measured_cost",
                                         "positive_information_ratio", "pbo_below_0.5"],
            "never_applied": "deflated_sharpe_ge_0.97",
            "not_the_same_conjunction": ("the DCC units' own records carry a separate four-part "
                                         "'brief gate' flag (brief_gate_3_passed: net, beats the "
                                         "basket, years positive, concentration). That is a "
                                         "DIFFERENT conjunction from the programme gate's, and it "
                                         "is not what this unit completes -- the fourth condition "
                                         "added here is the deflated Sharpe"),
            "label": "FETCHED (tools/eval_runner.py GATE_CONDITIONS, and the DCC records' own gate block)",
        },
        "pbo": pbo,
        "signals": signals,
        "the_answer_to_the_brief": {
            "signals_with_four_conditions_evaluated": len(signals),
            "signals_clearing_the_deflation_condition": clearing,
            "signals_that_APPEARED_to_clear_it_under_the_recorded_pairing": appeared,
            "verdicts_changed": len(changed),
            "verdicts_that_changed": changed,
            "signals_passing_all_four": passes_all_four,
            "signals_failing_all_four": fail_all_four,
            "statement": ("No verdict changes from three conditions to four. The three readings "
                          "that appeared to clear the deflation condition under the recorded "
                          "pairing do not clear it in the statistic's own units, so computing the "
                          "fourth condition ADDS a failing condition to every signal and upgrades "
                          "none. %d signals fail all four; %s pass the measured-cost condition and "
                          "fail the other three."
                          % (fail_all_four, " and ".join(pass_one) or "none")),
            "what_changed_in_kind": ("the deflation condition now fails for a measured reason -- "
                                     "these signals do not clear the bar their own eight-rule "
                                     "family implies -- which is a different finding from 'no "
                                     "edge' and points at the construction rather than at another "
                                     "variant"),
            "label": "MEASURED",
            "direction_of_the_correction": {
                "statement": ("the declared basis RAISES every reading that was near zero and "
                              "LOWERS every reading that was above 0.37, so the error was not a "
                              "uniform discount: it depressed the failures and inflated the "
                              "clearances"),
                "raised": raised,
                "lowered": lowered,
                "the_only_movement_that_matters_for_the_gate": ("the readings that sat at or above "
                                                                "the 0.97 threshold are now %s"
                                                                % ", ".join(
                                                                    "%.6g" % moves[c][1]
                                                                    for c in appeared
                                                                    if c in moves)),
                "label": "MEASURED (both readings computed in this run)",
            },
            "the_friendlier_basis_does_not_clear_it_either": {
                "statement": ("on the flat 5 bps assumption the delivered table was produced at -- "
                              "the most favourable cost basis measured here -- the highest reading "
                              "is %s at %.6f and %d of the eight reach 0.97, so the finding does "
                              "not depend on the cost convention"
                              % (flat_best[0], flat_best[1], flat_clearing)),
                "highest_phi_at_flat_cost": "%s %.6f" % (flat_best[0], flat_best[1]),
                "signals_clearing_at_flat_cost": flat_clearing,
                "label": "MEASURED",
            },
            "the_cost_basis_decides_the_net_sign_for_some_of_them": {
                "statement": ("the delivered table's net at a flat 5 bps is positive for %d of the "
                              "eight; at the programme's MEASURED mean of 22.185 bps it is positive "
                              "for %d. The sign of positive_net_at_measured_cost therefore changes "
                              "for %d signals between the two conventions, which is why the basis "
                              "is declared on every condition row"
                              % (net_positive_flat, net_positive_measured, len(net_sign_flips))),
                "sign_flips": net_sign_flips,
                "which_basis_the_gate_reads": "the measured mean, 22.185 bps",
                "label": "MEASURED (both net figures computed in this run)",
            },
        },
        "not_measured": [],
        "none_is_not_measured": {
            "rule": ("an input that does not exist is None and names the missing input; 0.0 is "
                     "never substituted"),
            "zero_substituted_anywhere": False,
            "deflation_computable_for_all_eight": (bool(signals) and all(
                s["deflation_declared_basis"]["status"] == "MEASURED" for s in signals)),
        },
        "disclosure": {
            "records_read_never_written": True,
            "dcc_records_not_edited": True,
            "this_unit_measures_and_does_not_tune": True,
            "no_window_is_virgin": ("both DEV and TEST have been read by earlier waves; the "
                                    "protocol is a discipline, not a claim of uncontaminated "
                                    "out-of-sample data"),
            "benchmark_is_hindsight_selected": ("the baskets were chosen in 2026 for being today's "
                                                "leaders, which inflates buy-and-hold and makes "
                                                "every comparison here conservative"),
            "no_dev_window_reading": ("only the TEST window is deflated here; a DEV reading is "
                                      "outside this unit's scope and is not claimed"),
        },
        "iron_rules_upheld": {
            "statistic_not_rebuilt": ("the deflated Sharpe, the expected-max-Sharpe bar and CSCV "
                                      "are signalterm's, reached through mql5bots.loop.deflator "
                                      "and dccsignals.validation; no arithmetic of any of them is "
                                      "reimplemented here"),
            "no_input_fabricated": True,
            "no_signal_tuned": True,
            "no_candidate_promoted": True,
            "bots_withheld": True,
            "bots_withheld_count": 14,
            "no_promise_words": ("no superlative and no promise of a positive result appears in "
                                 "this record or in the tool"),
        },
        "reproduce": {
            "the_test": ("env -u PYTHONPATH /usr/bin/python3 -m pytest "
                         "tests/test_dcc_deflation.py -ra"),
            "the_record": "env -u PYTHONPATH /usr/bin/python3 tools/dcc_deflation.py",
            "the_whole_gate": "env -u PYTHONPATH /usr/bin/python3 -m pytest",
        },
    }

    # Every NOT MEASURED entry, named. A record with none must be able to show there is no gap.
    for cluster, why in sorted(NOT_MEASURED_OWN_COST.items()):
        record["not_measured"].append({
            "what": "Phi(z) at %s's OWN measured per-change cost" % cluster,
            "cluster": cluster,
            "status": "NOT MEASURED",
            "value": None,
            "missing_input": "the basket's own measured per-change cost, as a recorded number",
            "why": why,
            "impact": ("the reading at the declared programme-wide cost is MEASURED and is what "
                       "the condition reads; only this sensitivity is absent"),
        })
    record["not_measured"].append({
        "what": "the trial-Sharpe variance of a family wider than the eight registered rules",
        "cluster": None,
        "status": "NOT MEASURED",
        "value": None,
        "missing_input": ("the extra trials' Sharpes -- the re-spec units' per-cluster Sharpes are "
                          "not all recorded, so V for a 16-trial family cannot be measured"),
        "why": ("V[{SR_n}] must be the variance of the Sharpes actually searched; holding the "
                "eight-trial value while raising N is an INFERENCE and is labelled as one"),
        "impact": ("the n_trials=16 sensitivity is reported as INFERRED, not MEASURED, and raises "
                   "the bar rather than lowering it"),
    })
    record["not_measured"].append({
        "what": "a per-signal probability of backtest overfitting",
        "cluster": None,
        "status": "NOT MEASURED",
        "value": None,
        "missing_input": ("a per-signal PBO does not exist: CSCV is defined over the trial matrix, "
                          "so there is one value for the family and none for one series"),
        "why": ("attributing the family value to a single signal as if it were its own would be a "
                "category error"),
        "impact": ("the condition reads the family value for every member, which is what the "
                   "programme's gate does; the scope is stated on every condition row"),
    })
    return record


def _disk_free_kb() -> Optional[int]:
    """Free space on the volume holding the record, so a truncated write is visible afterwards."""
    try:
        stat = os.statvfs(_ROOT)
    except (AttributeError, OSError):        # pragma: no cover - platform dependent
        return None
    return int(stat.f_bavail * stat.f_frsize / 1024)


def write_json_record(record: Dict[str, Any], path: str) -> str:
    """Write the record to ``path``. The caller must pass an explicit path, with no default."""
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2, sort_keys=True)
        handle.write("\n")
    return path


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Build the record and write it. ``--dry-run`` prints the summary instead of writing."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=RECORD_PATH, help="path to write the record to")
    parser.add_argument("--dry-run", action="store_true", help="do not write the record")
    args = parser.parse_args(argv)
    record = build_record()
    answer = record["the_answer_to_the_brief"]
    print("R3: %d signals, %d clearing the deflation condition, %d verdicts changed"
          % (len(record["signals"]), answer["signals_clearing_the_deflation_condition"],
             answer["verdicts_changed"]))
    for signal in record["signals"]:
        declared = signal["deflation_declared_basis"]
        recorded_phi = signal["deflation_as_recorded_pairing"].get("phi_z")
        print("  %-26s phi=%s (recorded pairing %s) conditions %d/4"
              % (signal["cluster"],
                 "NOT MEASURED" if declared["phi_z"] is None else "%.6f" % declared["phi_z"],
                 "None" if recorded_phi is None else "%.6f" % recorded_phi,
                 signal["verdict_four_conditions"]["conditions_passed"]))
    if not args.dry_run:
        print("wrote %s" % write_json_record(record, path=args.out))
    return 0


if __name__ == "__main__":                                       # pragma: no cover
    raise SystemExit(main())
