"""WAVE_ALPHA unit A1 — the gate measurement for the yield-curve macro regime.

WHAT THIS DOES
  Loads the frozen inputs, builds the PRE-REGISTERED trial family, and measures every trial under
  the wave's gate on a DEV window and a HELD-OUT TEST window:

      positive net at the MEASURED cost (22.185 bps)
      positive information ratio against buy-and-hold on the IDENTICAL window and axis
      deflated Sharpe Phi(z) >= 0.97
      PBO < 0.5

  It then feeds the primary's measurement through `harness/fix_contract.py` so the verdict is
  DERIVED rather than declared, and writes `out/wave_alpha/A1.json`.

  CPCV, purged K-fold, PBO and the deflated Sharpe are `signalterm`'s modules, wired through the
  adapters in `mql5bots.alpha.yield_curve_regime` — never rebuilt here.

INSTRUMENTS
  PRIMARY    the NASDAQ Composite (FRED `NASDAQCOM`), a broad, long-history, NON-SELECTED risk
             asset. The only long equity history in the workspace is a themed 49-name universe
             chosen for being winners, which would contaminate the buy-and-hold benchmark the gate
             compares against; FRED's index is unbiased and covers the whole signal window.
  SECONDARY  a 10Y Treasury duration position, CONSTRUCTED from FRED `DGS10` as
             ``carry - duration * dyield``. The duration is a documented convention (a 10Y par bond
             at ~5% has modified duration ~= 7.8), not a fitted parameter, and the sensitivity of
             the result to it is reported rather than hidden. It is a ROBUSTNESS line: the gate
             verdict attaches to the PRIMARY.

Run: env -u PYTHONPATH /usr/bin/python3 out/wave_alpha/measure_a1.py
"""
from __future__ import annotations

import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "src"))
    sys.path.insert(0, ROOT)

from mql5bots.alpha import yield_curve_regime as ycr          # noqa: E402
from mql5bots.loop import deflator as df                      # noqa: E402
from harness.fix_contract import ReSpec                       # noqa: E402

OUT = os.path.join(ROOT, "out", "wave_alpha")
DATA = os.path.join(OUT, "data")
MACRO = os.path.expanduser("~/knowledge/macro-data")
TRADING_DAYS = 252.0
DURATION = 8.0


# ------------------------------------------------------------------ statistics

def total_return(rets):
    equity = 1.0
    for r in rets:
        equity *= (1.0 + r)
    return equity - 1.0


def mean(values):
    return sum(values) / len(values)


def sample_sd(values):
    if len(values) < 2:
        return None
    m = mean(values)
    return math.sqrt(sum((x - m) ** 2 for x in values) / (len(values) - 1))


def annualized_sharpe(rets):
    sd = sample_sd(rets)
    if sd is None or sd <= 0.0:
        return None
    return mean(rets) / sd * math.sqrt(TRADING_DAYS)


def skew_and_raw_kurtosis(rets):
    n = len(rets)
    if n < 2:
        return None, None
    m = mean(rets)
    sd = sample_sd(rets)
    if sd is None or sd <= 0.0:
        return None, None
    skew = sum(((x - m) / sd) ** 3 for x in rets) / n
    kurt = sum(((x - m) / sd) ** 4 for x in rets) / n      # RAW (normal ~= 3)
    return skew, kurt


def max_drawdown(rets):
    equity = 1.0
    peak = 1.0
    worst = 0.0
    for r in rets:
        equity *= (1.0 + r)
        peak = max(peak, equity)
        worst = min(worst, equity / peak - 1.0)
    return worst


# ------------------------------------------------------------------ inputs

def measured_axis(dates_a, values_a, dates_b, values_b):
    """The sessions where BOTH series actually printed. `None` is NOT MEASURED, never a price."""
    lookup = dict(zip(dates_b, values_b))
    dates, left, right = [], [], []
    for date, value_a in zip(dates_a, values_a):
        if value_a is None:
            continue
        value_b = lookup.get(date)
        if value_b is None:
            continue
        dates.append(date)
        left.append(value_a)
        right.append(value_b)
    return dates, left, right


def load_inputs():
    spread_dates, spread = ycr.load_fred_csv(os.path.join(MACRO, "T10Y2Y.csv"))
    price_dates, price = ycr.load_fred_csv(os.path.join(DATA, "NASDAQCOM.csv"))
    yield_dates, tenyr = ycr.load_fred_csv(os.path.join(DATA, "DGS10.csv"))

    p_dates, p_spread, p_close = measured_axis(spread_dates, spread, price_dates, price)

    b_dates, b_spread, b_yield = measured_axis(spread_dates, spread, yield_dates, tenyr)
    b_close = [100.0]
    for i in range(1, len(b_yield)):
        carry = (b_yield[i - 1] / 100.0) / TRADING_DAYS
        b_close.append(b_close[-1] * (1.0 + carry - DURATION * (b_yield[i] - b_yield[i - 1]) / 100.0))

    return {
        "primary": {"dates": p_dates, "spread": p_spread, "closes": p_close},
        "secondary": {"dates": b_dates, "spread": b_spread, "closes": b_close},
    }


def window_indices(dates, window):
    return [i for i, date in enumerate(dates) if window[0] <= date <= window[1]]


def window_series(series, indices):
    return [series[i] for i in indices if series[i] is not None]


# ------------------------------------------------------------------ one trial

def measure_trial(spec, axis, window):
    """Net return, Sharpe and IR-vs-buy-and-hold for one trial, on one axis and one window."""
    dates, spread, closes = axis["dates"], axis["spread"], axis["closes"]
    idx = [i for i in window_indices(dates, window) if i >= 1]

    if spec["kind"] == "buyhold":
        targets = [1.0] * len(dates)
    else:
        targets = ycr.target_exposure(spread, threshold=spec["threshold"],
                                      scale=spec["scale"], direction=spec["direction"])
    executed = ycr.executed_exposure(targets, lag=1)
    net = ycr.strategy_returns(closes, executed, cost_bps=ycr.MEASURED_COST_BPS)
    bench = ycr.buyhold_returns(closes)

    net_w = window_series(net, idx)
    bench_w = window_series(bench, idx)
    cost_drag = sum(ycr.MEASURED_COST_BPS / 1e4 * abs(executed[i] - executed[i - 1]) for i in idx)
    switches = sum(1 for i in idx if abs(executed[i] - executed[i - 1]) > 0.0)

    return {
        "name": spec["name"],
        "kind": spec["kind"],
        "net_total_return": total_return(net_w),
        "buyhold_total_return": total_return(bench_w),
        "net_annualized_sharpe": annualized_sharpe(net_w),
        "information_ratio": ycr.information_ratio(net_w, bench_w),
        "max_drawdown": max_drawdown(net_w),
        "buyhold_max_drawdown": max_drawdown(bench_w),
        "switches": switches,
        "cost_drag": cost_drag,
        "n_observations": len(net_w),
        "_net_series": net_w,
        "_bench_series": bench_w,
    }


# ------------------------------------------------------------------ the gate

def run():
    inputs = load_inputs()
    family = ycr.trial_family()
    primary_axis = inputs["primary"]

    dev = [measure_trial(spec, primary_axis, ycr.DEV_WINDOW) for spec in family]
    test = [measure_trial(spec, primary_axis, ycr.TEST_WINDOW) for spec in family]
    dev_by = {t["name"]: t for t in dev}
    test_by = {t["name"]: t for t in test}
    primary = test_by["primary"]

    # --- deflated Sharpe: the search's breadth is the DECLARED family size, not a convenience.
    n_trials = float(len(family))
    sharpes = [t["net_annualized_sharpe"] for t in test if t["net_annualized_sharpe"] is not None]
    ts_mean = mean(sharpes)
    ts_var = sum((s - ts_mean) ** 2 for s in sharpes) / (len(sharpes) - 1)
    skew, kurt = skew_and_raw_kurtosis(primary["_net_series"])
    # --- THE DEFLATED SHARPE, FED ITS OWN CONTRACT: a PER-SESSION Sharpe with T = the return
    #     observation count. Before this line the gate handed the statistic the ANNUALISED Sharpe
    #     (0.5692...) together with the SESSION count (5438), which is the pairing the statistic's
    #     own docs forbid: ``z`` carries ``sqrt(T-1)``, so an annualised Sharpe multiplies roughly
    #     sqrt(252) into it while the moment term silently disagrees as well. The refusal that
    #     caught it was the deflator refusing an undeclared basis; the fix routes the input rather
    #     than restating the arithmetic.
    #
    #     ``deflated_sharpe_from_series`` is used because the book's own net return series is in
    #     hand: the per-period Sharpe and T are then derived from ONE array, so the two halves of
    #     the statistic cannot disagree. The trial variance is the one input that stays outside
    #     that array -- it is a variance of ANNUALISED trial Sharpes -- so it is de-annualised by
    #     the same factor, which keeps the Sharpe and the variance in one basis.
    dsr_prob = df.deflated_sharpe_from_series(
        primary["_net_series"], n_trials=n_trials,
        trial_sharpe_variance=(ts_var / TRADING_DAYS if ts_var is not None else None),
        skew=skew, kurtosis=kurt)

    # --- PBO over the trial matrix on the TEST window.
    pbo = ycr.probability_of_backtest_overfitting([t["_net_series"] for t in test])

    checks = {
        "positive_net_at_measured_cost": primary["net_total_return"] > 0.0,
        "positive_information_ratio": (primary["information_ratio"] is not None
                                       and primary["information_ratio"] > 0.0),
        "deflated_sharpe_ge_0.97": (dsr_prob is not None and dsr_prob >= 0.97),
        "pbo_below_0.5": (pbo is not None and pbo < 0.5),
    }
    gate_passed = all(checks.values())

    # --- the verdict is DERIVED. Baseline and alternative are both the incumbent behaviour on the
    #     same instrument: hold it, take every bar, no macro layer.
    respec = ReSpec(bot_id="A1_yield_curve_regime", dev=ycr.DEV_WINDOW, test=ycr.TEST_WINDOW)
    respec.pre_register(
        "risk dial on the FRED 10Y-2Y spread: exposure %.1f while a sustained inversion "
        "(>= %d consecutive printed sessions with T10Y2Y < 0) is in force, 1.0 otherwise; "
        "executed with a 1-session lag"
        % (ycr.PRIMARY_SCALE, ycr.SUSTAINED_INVERSION_SESSIONS),
        {"threshold": ycr.PRIMARY_THRESHOLD, "scale": ycr.PRIMARY_SCALE,
         "direction": ycr.PRIMARY_DIRECTION, "cost_bps": ycr.MEASURED_COST_BPS})
    respec.record_dev(total_return=dev_by["primary"]["net_total_return"],
                      sharpe=dev_by["primary"]["net_annualized_sharpe"])
    respec.record_test(total_return=primary["net_total_return"],
                       sharpe=primary["net_annualized_sharpe"], gate_passed=gate_passed)
    respec.record_baseline_test(total_return=primary["buyhold_total_return"])
    respec.record_alternative_test(total_return=primary["buyhold_total_return"])
    verdict = respec.verdict(require_beating_alternative=True)

    return {
        "inputs": inputs,
        "family": family,
        "dev": dev,
        "test": test,
        "dev_by": dev_by,
        "primary": primary,
        "n_trials": n_trials,
        "trial_sharpe_variance": ts_var,
        "skew": skew,
        "raw_kurtosis": kurt,
        "deflated_sharpe_phi_z": dsr_prob,
        "deflated_sharpe_basis": (
            "PER SESSION, T = return observations: deflated_sharpe_from_series on the primary net "
            "return series; trial_sharpe_variance de-annualised by 252 from the variance of "
            "ANNUALISED trial Sharpes"),
        "pbo": pbo,
        "checks": checks,
        "gate_passed": gate_passed,
        "verdict": verdict,
        "alternative_gap_pp": respec.alternative_gap_pp(),
    }


def brief(result):
    rows = []
    for t in result["test"]:
        rows.append({
            "name": t["name"],
            "net_total_return": round(t["net_total_return"], 4),
            "buyhold_total_return": round(t["buyhold_total_return"], 4),
            "sharpe": (round(t["net_annualized_sharpe"], 4)
                       if t["net_annualized_sharpe"] is not None else None),
            "ir": (round(t["information_ratio"], 4)
                   if t["information_ratio"] is not None else None),
            "switches": t["switches"],
            "cost_drag": round(t["cost_drag"], 5),
            "n": t["n_observations"],
        })
    return {
        "axis": {"first": result["inputs"]["primary"]["dates"][0],
                 "last": result["inputs"]["primary"]["dates"][-1],
                 "n": len(result["inputs"]["primary"]["dates"])},
        "gate": {
            "checks": result["checks"],
            "gate_passed": result["gate_passed"],
            "deflated_sharpe_phi_z": result["deflated_sharpe_phi_z"],
            "pbo": result["pbo"],
            "n_trials": result["n_trials"],
            "trial_sharpe_variance": result["trial_sharpe_variance"],
            "skew": result["skew"],
            "raw_kurtosis": result["raw_kurtosis"],
            "verdict": result["verdict"],
            "alternative_gap_pp": result["alternative_gap_pp"],
        },
        "dev_primary": {k: v for k, v in result["dev_by"]["primary"].items()
                        if not k.startswith("_")},
        "test": rows,
    }


if __name__ == "__main__":
    print(json.dumps(brief(run()), indent=1, default=str))
