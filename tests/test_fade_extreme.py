"""
Bot #1 — FadeExtreme. Behavioural contract, written BEFORE the module exists.

THE THESIS, AND THE MEASUREMENT IT COMES FROM
  Six years of real-tick grid data (EURUSD H1, 2019-2024, 12 cells) showed the fleet's
  Donchian breakout buying strength and selling weakness on a MEAN-REVERTING instrument.
  The signature was 2020: **0 winners from 23 trades** on the breakout. FadeExtreme is the
  deliberate inverse — it sells strength and buys weakness.

WHAT THIS FILE PINS
  1. SIGN — a close ABOVE the upper band produces a SELL; a close BELOW the lower band
     produces a BUY. This is the inverse of the breakout child and is the whole thesis.
  2. THE CONTRAST TEST — on identical bars, FadeExtreme and the breakout child must take
     OPPOSITE sides whenever both fire. If they agree, the module is a breakout under a new
     name and the measured premise is unimplemented.
  3. THE IRON INVARIANT — no entry decision without a stop (Decision.validate enforces it;
     this asserts the strategy never relies on the caller to catch it).
  4. DETERMINISM — no clock, no RNG: identical inputs give an identical decision sequence.
  5. PARAMS — a non-empty search space, round-trips, and rejects unknown keys.
  6. RISK GATE — the hard gate is consulted before any entry is proposed.

Run: pytest tests/test_fade_extreme.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

from typing import List

import pytest

from harness.market import make_bars
from mql5bots import registry
from mql5bots.core import AccountState, Bar, ConfigError, Decision, RiskLimits

FE = "fade_extreme"


def _account(equity: float = 10_000.0, positions: int = 0) -> AccountState:
    from mql5bots.core import Position
    a = AccountState(balance=equity, equity=equity, day_start_equity=equity)
    for i in range(positions):
        a.positions.append(Position(symbol="EURUSD", side="buy", lots=0.1,
                                    entry=1.10, stop=1.09, ticket=i + 1))
    return a


def _cls():
    return registry.get(FE)


def _strategy(**kw):
    return _cls()(**kw)


def _bars(n: int = 140):
    """`chop` is the harness' documented MEAN-REVERTING regime.

    (The name is `chop`, not `mean_reverting` — an unknown regime silently falls through to
    the default and the fixture would not be mean-reverting at all.)
    """
    return make_bars(n=n, seed=4242, regime="chop")


# ------------------------------------------------------------------ registration

def test_fade_extreme_is_registered():
    assert FE in registry.all_strategies(), (
        "module must register itself via @register — auto-discovery imports the sibling and "
        "the registry test pins it, so a missing entry is visible")


def test_exposes_name_and_valid_limits():
    cls = _cls()
    assert cls.name == FE
    assert isinstance(cls.limits, RiskLimits)
    cls.limits.validate()


# ------------------------------------------------------------------ the sign (the thesis)

def test_a_close_above_the_upper_band_fades_by_selling():
    """The measured breakout buys this bar. FadeExtreme must SELL it."""
    s = _strategy(lookback=10, sigma=1.0)
    hist = _bars(60)
    acct = _account()
    # construct a bar that closes far ABOVE the recent range
    hi = max(b.high for b in hist[-10:])
    spike = Bar(time=hist[-1].time + 60, open=hist[-1].close, high=hi * 1.02,
                low=hist[-1].close, close=hi * 1.02)
    d = s.on_bar(spike, hist, acct)
    assert d.action == "sell", "an upside extreme must be faded (sold), got %r" % d.action
    assert d.stop is not None and d.stop > spike.close, "the stop must sit above the short"


def test_a_close_below_the_lower_band_fades_by_buying():
    s = _strategy(lookback=10, sigma=1.0)
    hist = _bars(60)
    acct = _account()
    lo = min(b.low for b in hist[-10:])
    spike = Bar(time=hist[-1].time + 60, open=hist[-1].close, high=hist[-1].close,
                low=lo * 0.98, close=lo * 0.98)
    d = s.on_bar(spike, hist, acct)
    assert d.action == "buy", "a downside extreme must be faded (bought), got %r" % d.action
    assert d.stop is not None and d.stop < spike.close, "the stop must sit below the long"


def test_a_close_inside_the_bands_holds():
    s = _strategy(lookback=10, sigma=2.5)
    hist = _bars(60)
    d = s.on_bar(hist[-1], hist[:-1], _account())
    assert d.action == "hold", "no extreme means no trade, got %r" % d.action


# ------------------------------------------------------------------ THE CONTRAST TEST

def test_fade_extreme_takes_the_opposite_side_to_the_breakout_child():
    """On identical bars the two must not take the same side when both fire.

    This is the test that proves the measured premise is IMPLEMENTED rather than described:
    if FadeExtreme agrees with the breakout anywhere, it is a breakout renamed.
    """
    from mql5bots.news_guard import _BreakoutChild

    hist = _bars(120)
    acct = _account()
    fade = _strategy(lookback=20, sigma=1.5)
    brk = _BreakoutChild(lookback=20, atr_mult=1.5)

    both_fired = 0
    for i in range(25, len(hist)):
        window = hist[:i]
        bar = hist[i]
        d_f = fade.on_bar(bar, window, _account())
        d_b = brk.on_bar(bar, window, _account())
        if d_f.action in ("buy", "sell") and d_b.action in ("buy", "sell"):
            both_fired += 1
            assert d_f.action != d_b.action, (
                "bar %d: both took %r — FadeExtreme is not the inverse of the breakout"
                % (i, d_f.action))
    assert both_fired > 0, (
        "no bar produced an entry from BOTH strategies, so the contrast was never exercised; "
        "the fixture must contain extremes or this test asserts nothing")


# ------------------------------------------------------------------ iron invariant

def test_never_returns_a_naked_entry_over_every_fixture_bar():
    s = _strategy()
    bars = _bars(150)
    hist: List[Bar] = []
    for b in bars:
        d = s.on_bar(b, hist, _account())
        assert isinstance(d, Decision)
        if d.action in ("buy", "sell"):
            assert d.stop is not None, "naked entry at %r" % (b,)
            assert d.lots > 0
        d.validate()
        hist.append(b)


def test_holds_when_already_positioned():
    s = _strategy(lookback=10, sigma=1.0)
    hist = _bars(60)
    hi = max(b.high for b in hist[-10:])
    spike = Bar(time=hist[-1].time + 60, open=hist[-1].close, high=hi * 1.02,
                low=hist[-1].close, close=hi * 1.02)
    d = s.on_bar(spike, hist, _account(positions=1))
    assert d.action == "hold", "one position is the fleet default; a second is not proposed"


# ------------------------------------------------------------------ determinism & params

def test_is_deterministic():
    a = _strategy(lookback=20, sigma=2.0)
    b = _strategy(lookback=20, sigma=2.0)
    hist = _bars(90)
    for i in range(30, len(hist)):
        da = a.on_bar(hist[i], hist[:i], _account())
        db = b.on_bar(hist[i], hist[:i], _account())
        assert da == db, "same inputs diverged at bar %d" % i


def test_params_are_a_non_empty_search_space_and_roundtrip():
    s = _strategy()
    p = dict(s.params())
    assert p, "params() must expose a search space for the evolution harness"
    for k, v in p.items():
        assert isinstance(k, str) and isinstance(v, float)
    s.set_params(p)
    assert s.params() == p
    with pytest.raises(ConfigError):
        s.set_params({"__no_such_param__": 1.0})


def test_rejects_nonsense_parameters():
    with pytest.raises(ConfigError):
        _strategy(lookback=0)
    with pytest.raises(ConfigError):
        _strategy(sigma=0.0)


# ------------------------------------------------------------------ e2e through the fleet

def test_runs_clean_end_to_end_and_breaches_nothing():
    from harness.evaluate import run_e2e
    res = run_e2e(_cls(), _bars(200))
    assert res.errors == [], "strategy raised during e2e: %s" % res.errors[:3]
    assert res.risk_breaches == 0, "risk gate failed %d time(s)" % res.risk_breaches
