"""
TDD contract for bot #6 — News/Calendar Guard.

Written before the implementation. The guard is a veto layer: it wraps a child strategy and
blocks entries inside a window around scheduled events. It must use an INJECTED clock — a
strategy that reads the system clock is not testable and not reproducible.
"""
from __future__ import annotations

import pytest

from harness.market import golden_bars, make_bars
from mql5bots.core import AccountState, Bar, ConfigError, Decision, RiskLimits
from mql5bots.news_guard import NewsGuard

T0 = 1_760_000_000
EVENTS = [(T0 + 3600, "NFP"), (T0 + 7200, "CPI")]


class _AlwaysBuy:
    name = "always_buy"

    def on_bar(self, bar, history, account):
        return Decision(action="buy", lots=1.0, stop=bar.close - 5.0, reason="always")

    def params(self):
        return {"unused": 0.0}

    def set_params(self, params):
        return None


def _acct(equity=10_000.0):
    return AccountState(balance=equity, equity=equity, day_start_equity=equity)


def _bar(price=2000.0):
    return Bar(time=T0, open=price, high=price + 1.0, low=price - 1.0, close=price)


def test_blocks_entries_inside_the_pre_event_window():
    g = NewsGuard(child=_AlwaysBuy(), events=EVENTS, window_before_min=30.0,
                  window_after_min=15.0, clock=lambda: T0 + 3600 - 600)   # 10 min before NFP
    d = g.on_bar(_bar(), [], _acct())
    assert d.action == "hold"
    assert "news" in d.reason.lower()
    assert g.stats()["blocked_news"] == 1


def test_blocks_entries_inside_the_post_event_window():
    g = NewsGuard(child=_AlwaysBuy(), events=EVENTS, window_before_min=30.0,
                  window_after_min=15.0, clock=lambda: T0 + 3600 + 300)   # 5 min after NFP
    assert g.on_bar(_bar(), [], _acct()).action == "hold"


def test_allows_entries_outside_the_window():
    g = NewsGuard(child=_AlwaysBuy(), events=EVENTS, window_before_min=30.0,
                  window_after_min=15.0, clock=lambda: T0)                # an hour before NFP
    d = g.on_bar(_bar(), [], _acct())
    assert d.action == "buy"
    assert g.stats()["allowed"] == 1


def test_fails_closed_when_the_calendar_is_missing():
    """No calendar data must BLOCK, not silently allow. Failing open is the dangerous default."""
    g = NewsGuard(child=_AlwaysBuy(), events=None, clock=lambda: T0)
    d = g.on_bar(_bar(), [], _acct())
    assert d.action == "hold"
    assert "calendar" in d.reason.lower()
    assert g.stats()["blocked_no_calendar"] == 1


def test_uses_the_injected_clock_only():
    """Two guards, same bar, different injected clocks -> different decisions."""
    inside = NewsGuard(child=_AlwaysBuy(), events=EVENTS, clock=lambda: T0 + 3600 - 60)
    outside = NewsGuard(child=_AlwaysBuy(), events=EVENTS, clock=lambda: T0)
    assert inside.on_bar(_bar(), [], _acct()).action == "hold"
    assert outside.on_bar(_bar(), [], _acct()).action == "buy"


def test_event_window_edges_are_inclusive_of_the_configured_bounds():
    g = NewsGuard(child=_AlwaysBuy(), events=EVENTS, window_before_min=30.0,
                  window_after_min=15.0, clock=lambda: T0 + 3600 - 1800)   # exactly -30 min
    assert g.on_bar(_bar(), [], _acct()).action == "hold"


def test_rejects_a_negative_window():
    with pytest.raises(ConfigError):
        NewsGuard(child=_AlwaysBuy(), events=EVENTS, window_before_min=-1.0, clock=lambda: T0)


def test_params_are_a_search_space_and_roundtrip():
    g = NewsGuard(child=_AlwaysBuy(), events=EVENTS, clock=lambda: T0)
    p = g.params()
    assert p and all(isinstance(v, float) for v in p.values())
    g.set_params(p)
    assert g.params() == p
    with pytest.raises(ConfigError):
        g.set_params({"nope": 1.0})


def test_is_deterministic():
    from harness.evaluate import run_e2e
    a = run_e2e(NewsGuard, golden_bars()[:120])
    b = run_e2e(NewsGuard, golden_bars()[:120])
    assert a.metrics == b.metrics
