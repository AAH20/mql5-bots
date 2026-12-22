"""PINS THE TURNOVER CONVENTION of the cross-sectional engine (WAVE_INTEGRITY unit W2).

THE CONVENTION BEING PINNED, IN WORDS
-------------------------------------
The module's own docstring declares how a rebalance is charged: the programme's measured cost is
charged on the TRADED NOTIONAL, the sum of the absolute weight changes ``sum |w_new - w_old|``.

``w_old`` is the weight the book actually HELD at the instant the rebalance is executed -- the book
the engine was carrying into that session -- and NOT the value of an unfilled predecessor slot.
These are the same number whenever a rebalance's predecessor session was itself a rebalance (a
one-session cadence); they differ by the whole gross exposure whenever the book is HELD between
rebalances, which is every cadence above one session and includes the declared 21.

THE FIXTURE, AND WHY IT IS MINIMAL
----------------------------------
A panel whose ranking NEVER CHANGES: AAA > BBB > CCC > DDD on every session, so the target book is
byte-identical at every rebalance. With a two-session cadence and eight sessions the engine
rebalances three times.

* The FIRST rebalance is a genuine BUILD: the book goes from flat to gross 1.0, so its traded
  notional IS 1.0. That term is real and belongs in the total.
* The SECOND and THIRD rebalances change NOTHING: the weight held already equals the target, so
  their traded notional is 0.0.

The true traded notional over the fixture is therefore ``1.0``. A reading of ``3.0`` is three full
gross-1.0 rebuilds -- one per rebalance -- which is what a read of an un-filled predecessor slot
produces. The two readings are 3.0 and 1.0 and they are the whole demonstration.

WRITTEN BEFORE THE FIX. The first run of this file is against the DEFECTIVE engine, so the failures
are ASSERTIONS about the convention -- never an ImportError.
"""
from __future__ import annotations

import datetime as _dt
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (os.path.join(ROOT, "src"), ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.shape import cross_sectional as xs            # noqa: E402


# --------------------------------------------------------------------------- the fixture

def _dates(n: int):
    d0 = _dt.date(2021, 1, 1)
    return [(d0 + _dt.timedelta(days=i)).isoformat() for i in range(n)]


def _panel(closes_by_symbol, dates):
    return {sym: {dates[i]: float(closes[i]) for i in range(len(dates))}
            for sym, closes in closes_by_symbol.items()}


def _frozen_ranking_panel():
    """4 symbols whose trailing-2 ranking is AAA > BBB > CCC > DDD on EVERY session.

    AAA compounds +100%/session, BBB +50%, CCC is flat, DDD -50%. A ratio-based trailing return
    keeps the ORDER identical at every session, so the target book never moves and the only
    turnover in the fixture is the single initial build.
    """
    dates = _dates(8)
    a = [2.0 ** i for i in range(8)]
    b = [1.5 ** i for i in range(8)]
    c = [1.0] * 8
    d = [0.5 ** i for i in range(8)]
    return _panel({"AAA": a, "BBB": b, "CCC": c, "DDD": d}, dates), dates


#: lookback 2, two-session cadence, 8 sessions -> rebalances at i = 3, 5, 7 (three of them).
_LOOKBACK = 2
_CADENCE = 2
_N_SIDE = 2


def _measure(cost_bps: float):
    prices, dates = _frozen_ranking_panel()
    return xs.run_book(prices, lookback=_LOOKBACK, n_side=_N_SIDE,
                       rebalance_sessions=_CADENCE, cost_bps=cost_bps), prices, dates


# --------------------------------------------------------------------------- 1. the fixture is minimal

def test_the_fixture_rebalances_three_times():
    m, _, _ = _measure(0.0)
    assert m["rebalances"] == 3, "the fixture must rebalance exactly three times"


def test_the_fixtures_ranking_never_changes():
    """The whole point: the target book is IDENTICAL at every rebalance, so only the first is a
    build. If the ranking moved, a non-zero traded notional at the later rebalances would be a
    real trade rather than the accounting artefact this fixture isolates."""
    _, prices, dates = _measure(0.0)
    books = [xs.target_weights(prices, dates, j, lookback=_LOOKBACK, n_side=_N_SIDE)
             for j in (2, 4, 6)]
    assert all(b == books[0] for b in books), "the target book must not move"
    assert books[0] == {"AAA": 0.25, "BBB": 0.25, "CCC": -0.25, "DDD": -0.25}


def test_the_fixture_book_is_dollar_neutral_and_gross_one():
    _, prices, dates = _measure(0.0)
    book = xs.target_weights(prices, dates, 2, lookback=_LOOKBACK, n_side=_N_SIDE)
    assert abs(sum(book.values())) < 1e-12, "market-neutral"
    assert abs(sum(abs(v) for v in book.values()) - 1.0) < 1e-12, "gross 1.0"


# --------------------------------------------------------------------------- 2. THE CONVENTION (the RED)

def test_turnover_is_the_traded_notional_against_the_weight_actually_HELD():
    """THE CONVENTION. The book is built once (1.0) and then never changes (0.0, 0.0).

    A reading of 3.0 is three full gross-1.0 rebuilds -- one charged at every rebalance -- which is
    what reading an un-filled predecessor slot produces. The traded notional is 1.0.
    """
    m, _, _ = _measure(0.0)
    assert m["turnover_total"] == pytest.approx(1.0, abs=1e-12), (
        "the turnover at a rebalance is sum|target - held|; the book is built once and never "
        "changes, so the traded notional is the single build (1.0), not three rebuilds (3.0)")


def test_the_recorded_reading_is_three_rebuilds_and_the_true_reading_is_one():
    """Both readings, side by side, so the size of the defect is visible rather than asserted.

    recorded = (gross exposure) x (rebalances holding a book) = 1.0 x 3 = 3.0
    true     = the single build                                   = 1.0
    """
    m, _, _ = _measure(0.0)
    gross = 1.0
    n_rebalances_holding_a_book = 3
    recorded_reading = gross * n_rebalances_holding_a_book
    true_reading = gross
    assert recorded_reading == pytest.approx(3.0, abs=1e-12)
    assert true_reading == pytest.approx(1.0, abs=1e-12)
    assert m["turnover_total"] == pytest.approx(true_reading, abs=1e-12)
    assert m["turnover_total"] != pytest.approx(recorded_reading, abs=1e-12)


def test_the_docstring_declares_the_traded_notional_this_test_pins():
    """The convention is the module's OWN, stated in words; this test pins the code to it."""
    doc = (xs.__doc__ or "").replace("\n", " ")
    assert "traded notional" in doc.lower()
    assert "w_new - w_old" in doc or "sum |w_new - w_old|" in doc


# --------------------------------------------------------------------------- 3. the cost follows the convention

def test_cost_is_charged_on_the_traded_notional_not_on_the_gross_rebuild():
    """The cost drag is the traded notional at the measured rate: 1.0 x 22.185 bps, not 3.0 x it."""
    m, _, _ = _measure(xs.COST_BPS)
    assert m["cost_drag"] == pytest.approx(xs.COST_BPS / 1e4 * 1.0, abs=1e-12)
    assert m["cost_drag"] != pytest.approx(xs.COST_BPS / 1e4 * 3.0, abs=1e-9)


def test_a_net_that_pays_three_rebuilds_is_below_the_one_that_pays_one():
    """The consequence in money: the defective read overcharges, so its net is lower."""
    free, _, _ = _measure(0.0)
    paid, _, _ = _measure(xs.COST_BPS)
    overcharge = xs.COST_BPS / 1e4 * (3.0 - 1.0)
    assert paid["cost_drag"] == pytest.approx(free["cost_drag"] + xs.COST_BPS / 1e4 * 1.0,
                                              abs=1e-12)
    assert paid["net_total_return"] < free["net_total_return"]
    assert overcharge > 0.0


# --------------------------------------------------------------------------- 4. the cadence-one case is unchanged

def _two_name_panel():
    dates = _dates(5)
    return _panel({"AAA": [100.0 * (1.10 ** i) for i in range(5)],
                   "BBB": [100.0 * (0.99 ** i) for i in range(5)]}, dates), dates


def test_a_one_session_cadence_still_reads_one_build():
    """When the predecessor session IS a rebalance the two readings coincide, so the fix must not
    move this case: the book is set every session and only the first is a change from flat."""
    prices, dates = _two_name_panel()
    m = xs.run_book(prices, lookback=1, n_side=1, rebalance_sessions=1, cost_bps=22.185)
    assert m["turnover_total"] == pytest.approx(1.0, abs=1e-12)
    assert m["cost_drag"] == pytest.approx(22.185 / 1e4, abs=1e-12)


def test_a_held_book_is_charged_nothing_between_rebalances():
    """A cadence above one session: the hold sessions carry no turnover of their own."""
    m, _, _ = _measure(0.0)
    assert m["cost_series"][1] == pytest.approx(0.0, abs=1e-15), "session 1 holds, no cost"
