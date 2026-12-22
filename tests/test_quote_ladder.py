"""
TDD contract for bot #5 — Inventory-Controlled Quote Ladder (Avellaneda-Stoikov).

Written before the implementation. The quotes skew against inventory via the reservation
price; the inventory cap is hard. This is spread capture with inventory limits — the tests
assert it is never described as HFT or as a latency product.
"""
from __future__ import annotations

import pytest

from harness.market import golden_bars
from mql5bots.core import AccountState, Bar, ConfigError, Decision, Position, RiskLimits
from mql5bots.quote_ladder import QuoteLadder


def _acct(equity=10_000.0, inventory=0.0):
    pos = []
    if inventory:
        pos = [Position(symbol="FIXTURE", side="buy" if inventory > 0 else "sell",
                        lots=abs(inventory), entry=2000.0, stop=1990.0, ticket=1)]
    return AccountState(balance=equity, equity=equity, day_start_equity=equity, positions=pos)


def _bar(price=2000.0):
    return Bar(time=1_760_000_000, open=price, high=price + 2.0, low=price - 2.0, close=price)


def test_quotes_are_skewed_down_when_long():
    q = QuoteLadder()
    flat = q.quote(mid=2000.0, inventory=0.0, sigma=0.02, horizon=0.5)
    long = q.quote(mid=2000.0, inventory=+5.0, sigma=0.02, horizon=0.5)
    assert long["bid"] < flat["bid"]
    assert long["ask"] < flat["ask"]


def test_quotes_are_skewed_up_when_short():
    q = QuoteLadder()
    flat = q.quote(mid=2000.0, inventory=0.0, sigma=0.02, horizon=0.5)
    short = q.quote(mid=2000.0, inventory=-5.0, sigma=0.02, horizon=0.5)
    assert short["bid"] > flat["bid"]
    assert short["ask"] > flat["ask"]


def test_reservation_price_is_monotonic_in_inventory():
    q = QuoteLadder()
    prices = [q.quote(mid=2000.0, inventory=float(i), sigma=0.02, horizon=0.5)["reservation"]
              for i in (-5, -2, 0, 2, 5)]
    assert prices == sorted(prices, reverse=True), "reservation price must fall as inventory rises"


def test_spread_is_positive_and_wider_than_the_modelled_cost():
    q = QuoteLadder(min_spread=0.10)
    out = q.quote(mid=2000.0, inventory=0.0, sigma=0.01, horizon=0.5)
    assert out["ask"] > out["bid"]
    assert (out["ask"] - out["bid"]) >= 0.10


def test_spread_widens_with_volatility():
    q = QuoteLadder()
    calm = q.quote(mid=2000.0, inventory=0.0, sigma=0.005, horizon=0.5)
    wild = q.quote(mid=2000.0, inventory=0.0, sigma=0.05, horizon=0.5)
    assert (wild["ask"] - wild["bid"]) > (calm["ask"] - calm["bid"])


def test_inventory_cap_is_enforced_through_the_decision_interface():
    q = QuoteLadder(inventory_cap=3.0)
    acct = _acct(inventory=+3.0)                      # already at the cap
    d = q.on_bar(_bar(), [], acct)
    assert d.action in ("hold", "close")
    if d.action == "close":
        assert "cap" in d.reason.lower()


def test_never_emits_an_entry_without_a_stop():
    """The fleet iron invariant applies to the market maker too: the inventory cap IS the stop."""
    q = QuoteLadder(inventory_cap=5.0)
    d = q.on_bar(_bar(), [], _acct())
    if d.action in ("buy", "sell"):
        assert d.stop is not None and d.lots > 0


def test_source_contains_no_latency_or_hft_claim():
    """Honesty gate: this bot is spread capture with inventory limits, not HFT."""
    import inspect
    from mql5bots import quote_ladder
    src = inspect.getsource(quote_ladder).lower()
    for banned in ("microsecond", "nanosecond", "ultra-low-latency", "hft", "colocation"):
        assert banned not in src, "banned claim %r in quote_ladder source" % banned


def test_rejects_a_non_positive_inventory_cap():
    with pytest.raises(ConfigError):
        QuoteLadder(inventory_cap=0.0)


def test_params_roundtrip_and_determinism():
    from harness.evaluate import run_e2e
    q = QuoteLadder()
    p = q.params()
    assert p and all(isinstance(v, float) for v in p.values())
    q.set_params(p)
    assert q.params() == p
    with pytest.raises(ConfigError):
        q.set_params({"nope": 1.0})
    a = run_e2e(QuoteLadder, golden_bars()[:120])
    b = run_e2e(QuoteLadder, golden_bars()[:120])
    assert a.metrics == b.metrics
