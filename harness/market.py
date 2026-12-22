"""
Deterministic synthetic market data for the fleet's tests and harness.

WHY SYNTHETIC AND SEEDED: tests must be reproducible and hermetic. A generator with a fixed
seed produces the same bars on every machine, so a failing e2e run is always reproducible and
never depends on a broker feed. This is NOT market data and must never be described as such —
it is a fixture for exercising logic. Real-data validation requires the MT5 Strategy Tester,
which needs MetaEditor (absent on this host).
"""
from __future__ import annotations

from typing import List, Optional, Tuple

from mql5bots.core import Bar, Tick


class _LCG:
    """Tiny deterministic PRNG — avoids depending on random's implementation details."""

    def __init__(self, seed: int) -> None:
        self.state = seed & 0xFFFFFFFF

    def next(self) -> float:
        """Uniform in [0, 1)."""
        self.state = (1103515245 * self.state + 12345) & 0x7FFFFFFF
        return self.state / 0x7FFFFFFF


def make_bars(n: int = 500, seed: int = 20261011, start: float = 2000.0,
              regime: str = "mixed", tick: float = 0.01,
              spread: float = 0.30) -> List[Bar]:
    """Generate n deterministic OHLC bars.

    regime: 'trend' (drift up), 'chop' (mean-reverting), 'shock' (a crash mid-series),
            'mixed' (all three in sequence).
    """
    rng = _LCG(seed)
    bars: List[Bar] = []
    price = start
    t0 = 1_760_000_000

    for i in range(n):
        pos = i / float(max(n - 1, 1))
        if regime == "trend":
            drift = 0.0006
        elif regime == "chop":
            drift = 0.0
        elif regime == "shock":
            drift = -0.004 if 0.45 <= pos <= 0.55 else 0.0004
        else:  # mixed
            drift = 0.0008 if pos < 0.33 else (0.0 if pos < 0.66 else -0.002)

        vol = 0.004 + 0.006 * rng.next()
        shock = (rng.next() - 0.5) * 2.0
        o = price
        c = max(1.0, o * (1.0 + drift + shock * vol))
        wick = abs(c - o) + o * vol * 0.5
        h = max(o, c) + wick * rng.next()
        l = min(o, c) - wick * rng.next()
        bars.append(Bar(time=t0 + i * 3600, open=round(o, 5), high=round(h, 5),
                        low=round(l, 5), close=round(c, 5),
                        tick_volume=round(100 + 900 * rng.next(), 1)))
        price = c
    return bars


def bars_to_ticks(bars: List[Bar], spread: float = 0.30) -> List[Tick]:
    """Expand bars to a mid/ask tick stream (close only) for tick-driven strategies."""
    out: List[Tick] = []
    for b in bars:
        out.append(Tick(time=b.time, bid=b.close - spread / 2.0,
                        ask=b.close + spread / 2.0, volume=b.tick_volume))
    return out


def golden_bars() -> List[Bar]:
    """The canonical fixture. Every e2e test uses this exact series."""
    return make_bars(n=500, seed=20261011, regime="mixed")


def stress_bars() -> List[Bar]:
    """A crash-regime fixture — the drawdown gate must fire on this one."""
    return make_bars(n=400, seed=424242, regime="shock")


def split_regimes() -> Tuple[List[Bar], List[Bar], List[Bar]]:
    """(trend, chop, shock) — for out-of-sample discipline checks."""
    return (make_bars(n=300, seed=1, regime="trend"),
            make_bars(n=300, seed=2, regime="chop"),
            make_bars(n=300, seed=3, regime="shock"))


def assert_deterministic(seed: int = 7) -> Optional[str]:
    """Return None when two generations from one seed match, else the mismatch."""
    a = make_bars(n=50, seed=seed)
    b = make_bars(n=50, seed=seed)
    return None if a == b else "non-deterministic generator"
