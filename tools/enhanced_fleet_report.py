"""Enhanced validation for the MQL5 FX fleet: deflated Sharpe, MinBTL, and an honest PBO verdict.

Numbers are the real-tick per-year nets from docs/multi_year_*/ reports (10,000 USD, leverage 1:1,
Optimization=0). Statistics come from signalterm's validated modules; nothing is rebuilt.
"""
from __future__ import annotations

import os
import sys

SIG = os.path.expanduser("~/knowledge/signal-terminal/src")
if SIG not in sys.path:
    sys.path.insert(0, SIG)

from signalterm.backtest.metrics.deflated import (deflated_sharpe,          # noqa: E402
                                                  expected_max_sharpe)
from signalterm.backtest.metrics.minbtl import minbtl                        # noqa: E402
from signalterm.backtest.metrics.pbo import probability_of_backtest_overfitting  # noqa: E402

DEPOSIT = 10000.0

# per-year net P&L in USD, from the real-tick grids. Year is implied by position.
FLEET = {
    "FadeExtreme (EURUSD H1)":   {2019: -297.59, 2020: -678.19, 2021: -171.47,
                                  2022: -323.85, 2023: -93.83, 2024: 328.65},
    "GoldTrend (XAUUSD H4)":     {2020: 946.23, 2021: -254.33, 2022: -1792.94,
                                  2023: 312.53, 2024: 1624.87},
    "VolExpansion (GBPJPY H1)":  {2019: 473.73, 2020: -1432.69, 2021: 592.93,
                                  2022: -671.50, 2023: 793.55, 2024: 316.77},
    "SessionBreak (EURUSD H1)":  {2019: -136.54, 2020: 860.37, 2021: 633.92,
                                  2022: -628.32, 2023: 333.59, 2024: -487.50},
}


def ann_sharpe(by_year):
    r = [v / DEPOSIT for _, v in sorted(by_year.items())]
    n = len(r)
    if n < 2:
        return None, r
    m = sum(r) / n
    var = sum((x - m) ** 2 for x in r) / (n - 1)
    sd = var ** 0.5
    return (m / sd if sd > 0 else None), r


def moments(r):
    n = len(r)
    if n < 3:
        return None, None
    m = sum(r) / n
    var = sum((x - m) ** 2 for x in r) / (n - 1)
    sd = var ** 0.5
    if sd <= 0:
        return None, None
    return (sum(((x - m) / sd) ** 3 for x in r) / n,
            sum(((x - m) / sd) ** 4 for x in r) / n)


print("=" * 104)
print("%-28s %5s %9s %10s %10s %10s" % ("BOT", "YRS", "TOT net", "annSharpe", "DSR(4)", "Phi(z)"))
print("=" * 104)

sharpes, series = {}, {}
for name, by_year in FLEET.items():
    s, r = ann_sharpe(by_year)
    sharpes[name] = s
    series[name] = r

trials = [v for v in sharpes.values() if v is not None]
tvar = 0.0
if len(trials) > 1:
    tm = sum(trials) / len(trials)
    tvar = sum((x - tm) ** 2 for x in trials) / (len(trials) - 1)

for name, by_year in FLEET.items():
    s = sharpes[name]
    r = series[name]
    sk, ku = moments(r)
    dsr = None
    if s is not None and sk is not None and ku is not None and len(trials) > 1:
        dsr = deflated_sharpe(s, float(len(trials)), tvar, float(len(r)), sk, ku)
    print("%-28s %5d %9.2f %10s %10s %10s" % (
        name, len(by_year), sum(by_year.values()),
        ("%+.3f" % s) if s is not None else "None",
        ("%+.3f" % dsr) if dsr is not None else "None",
        ("%.3f" % (dsr / s)) if (dsr is not None and s) else "None"))
print("=" * 104)

ems = expected_max_sharpe(float(len(trials)), tvar) if len(trials) > 1 else None
mb = minbtl(float(len(trials)), ems) if ems is not None else None
print("fleet trials: %d | trial-Sharpe variance: %.4f | E[max Sharpe]: %s" % (
    len(trials), tvar, ("%.3f" % ems) if ems is not None else "None"))
print("MinBTL required: %s | window available: 6.0 years" % (
    ("%.1f years" % mb) if mb is not None else "None"))

print()
print("--- PBO across the fleet (CSCV needs equal length + divisibility) ---")
n = min(len(v) for v in series.values())
trials_matrix = [v[:n] for v in series.values()]
for splits in (2, 4):
    if n % splits != 0 or n // splits < 2:
        print("  n_splits=%d -> NOT MEASURED (%d annual periods cannot form %d blocks of >=2)"
              % (splits, n, splits))
        continue
    print("  n_splits=%d -> PBO = %s" % (splits, probability_of_backtest_overfitting(trials_matrix, n_splits=splits)))
print()
print("  NOTE: %d ANNUAL observations per bot is far too few for CSCV to mean anything; the" % n)
print("  honest verdict for this fleet is that PBO is not measurable at annual resolution.")
