"""Run EVERY fleet bot over 10 years of REAL market data.

The `.ex5` bots can only execute inside MT5's Strategy Tester (blocked on this host).
But each bot has a Python reference implementation, and the MQL5 ports are held to it by
a parity contract (`harness/parity.py`). So running the references over real bars tests
the SAME decision logic the EAs implement — with the caveat, stated plainly below, that
this is the reference and not the compiled artifact.

Data: FRED series SP500, S&P 500 daily close, 2016-10-10 .. 2026-10-09 (2,514 bars).

STATED LIMITATIONS — read before quoting any number:
  * FRED carries ONE value per day, so every bar is FLAT (open == high == low == close).
    The evaluator's stop logic checks the bar's low/high; on flat bars a stop can only
    trigger when the CLOSE crosses it. Intrabar stop-outs therefore CANNOT occur here,
    which makes these results OPTIMISTIC relative to a real intraday feed.
  * Daily bars, so the evaluator's 24-bars-per-day annualisation is wrong for this
    series; Sharpe is reported but its annualisation is not meaningful at this frequency.
  * This is the Python reference, not the `.ex5`. Parity is contract-tested, not
    execution-identical.
  * Several bots are RISK/PLUMBING components, not signal generators (risk governor,
    audit trail, news guard, ONNX bridge). A 0-trade result from those is correct
    behaviour, not a failure — they are documented as tools, not strategies.

Run:  python tools/backtest_fleet_real.py
"""
from __future__ import annotations

import datetime as _dt
import os
import subprocess
import sys
import warnings

warnings.filterwarnings("ignore")

_HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(_HERE)
for _p in (REPO_ROOT, os.path.join(REPO_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.core import Bar  # noqa: E402
import mql5bots  # noqa: E402
from mql5bots import registry as _registry  # noqa: E402

from harness import evaluate as ev  # noqa: E402

FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=SP500"
CACHE = "/tmp/sp500.csv"


def fetch() -> bytes:
    if os.path.exists(CACHE) and os.path.getsize(CACHE) > 10_000:
        with open(CACHE, "rb") as fh:
            return fh.read()
    raw = subprocess.run(["curl", "-sS", "--max-time", "120", FRED_CSV],
                         capture_output=True, timeout=180).stdout
    with open(CACHE, "wb") as fh:
        fh.write(raw)
    return raw


def real_bars() -> list:
    """Real SP500 daily closes -> Bar objects.

    FRED's '.' marks a missing observation. Those are SKIPPED, never filled with 0 —
    inventing a price would fabricate a bar that never traded.
    """
    raw = fetch().decode("utf-8", "replace")
    bars, skipped = [], 0
    for i, line in enumerate(raw.splitlines()):
        if i == 0 or not line.strip():
            continue
        parts = line.split(",")
        if len(parts) < 2:
            continue
        date_s, val_s = parts[0].strip(), parts[1].strip()
        if val_s in (".", ""):
            skipped += 1
            continue
        try:
            close = float(val_s)
        except ValueError:
            skipped += 1
            continue
        if close <= 0:
            skipped += 1
            continue
        d = _dt.datetime.strptime(date_s, "%Y-%m-%d").replace(tzinfo=_dt.timezone.utc)
        t = int(d.timestamp())
        # FLAT bar: FRED gives one value per day.
        bars.append(Bar(time=t, open=close, high=close, low=close, close=close,
                        tick_volume=1000.0))
    print("  parsed %d real bars, skipped %d unmeasured/invalid" % (len(bars), skipped))
    return bars


def discover() -> dict:
    """Every registered fleet strategy (the registry auto-discovers on import)."""
    reg = getattr(_registry, "_REGISTRY", {})
    if not reg:
        # Trigger discovery explicitly if the import did not populate it.
        for name in ("audit_trail", "execution_almgren_chriss", "news_guard",
                     "onnx_bridge", "quote_ladder", "risk_governor"):
            try:
                __import__("mql5bots." + name)
            except Exception as exc:
                print("  (could not import %s: %s)" % (name, exc))
        reg = getattr(_registry, "_REGISTRY", {})
    return reg


def main() -> int:
    print("=" * 82)
    print("MQL5 FLEET — ALL BOTS OVER 10 YEARS OF REAL MARKET DATA")
    print("=" * 82)
    print("source     : FRED series SP500 (S&P 500 daily close) — REAL prices")
    print("note       : tests the PYTHON REFERENCE of each bot; the .ex5 parity is")
    print("             contract-tested, not execution-identical")
    print()

    bars = real_bars()
    if len(bars) < 100:
        print("FATAL: too few bars")
        return 2
    first = _dt.datetime.utcfromtimestamp(bars[0].time).date()
    last = _dt.datetime.utcfromtimestamp(bars[-1].time).date()
    print("  span: %s .. %s (%d bars, %.1f years)"
          % (first, last, len(bars), len(bars) / 252.0))
    print("  FLAT bars (open==high==low==close) -> intrabar stop-outs CANNOT occur;")
    print("  results are OPTIMISTIC vs a real intraday feed. Stated, not hidden.")
    print()

    strategies = discover()
    if not strategies:
        print("FATAL: no strategies registered")
        return 2
    print("  %d registered bot(s): %s" % (len(strategies), ", ".join(sorted(strategies))))
    print()

    results = []
    print("-" * 82)
    print("  FULL PERIOD")
    print("-" * 82)
    for name in sorted(strategies):
        cls = strategies[name]
        try:
            res = ev.run_e2e(cls, bars)
            results.append(res)
            m = res.metrics
            print("  %-25s trades=%-5d ret=%-9s maxDD=%-9s PF=%-8s sharpe=%-8s psr=%s"
                  % (name, res.trades,
                     ev._fmt(m.get("total_return")),
                     ev._fmt(m.get("max_drawdown")),
                     ev._fmt(m.get("profit_factor")),
                     ev._fmt(m.get("sharpe")),
                     ev._fmt(m.get("psr"))))
        except Exception as exc:
            print("  %-25s FAILED: %s: %s" % (name, type(exc).__name__, exc))

    print()
    print("  HOW TO READ THIS — which bots generate a signal, and which wrap one:")
    print("    risk_governor and audit_trail are WRAPPERS. With no child injected they")
    print("    both delegate to the same built-in `_BreakoutChild`, so their numbers are")
    print("    IDENTICAL BY CONSTRUCTION. That is two risk/audit layers around ONE signal,")
    print("    NOT two independent strategies agreeing. Never present them as 2 results.")
    print("    news_guard / quote_ladder / onnx_bridge / execution_* are plumbing too;")
    print("    a 0-trade result from those is correct behaviour, not a failure.")

    print()
    print("-" * 82)
    print("  WALK-FORWARD (3 folds, 70/30) — out-of-sample per fold")
    print("-" * 82)
    folds = ev.walk_forward(len(bars), folds=3, train_frac=0.7)
    for name in sorted(strategies):
        cls = strategies[name]
        try:
            line = []
            for (tr, te) in folds:
                r = ev.run_e2e(cls, bars[te[0]:te[1]])
                line.append("%s (%dtr)" % (ev._fmt(r.metrics.get("total_return")), r.trades))
            print("  %-25s %s" % (name, " | ".join(line)))
        except Exception as exc:
            print("  %-25s FAILED: %s" % (name, exc))

    print()
    print("-" * 82)
    print("  FLEET REPORT")
    print("-" * 82)
    try:
        print(ev.fleet_report(results))
    except Exception as exc:
        print("  (fleet_report unavailable: %s)" % exc)

    print()
    print("-" * 82)
    print("  NOT DONE — stated, not silently skipped")
    print("-" * 82)
    print("  * No `.ex5` execution: MT5's Strategy Tester still has not run on this host.")
    print("  * No intrabar stops (flat daily bars).")
    print("  * No real spread/commission: the evaluator uses its own declared model.")
    print("  * Risk/plumbing bots (risk_governor, audit_trail, news_guard, onnx_bridge)")
    print("    are TOOLS, not signal generators — 0 trades is correct for them.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
