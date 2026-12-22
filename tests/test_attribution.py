"""TDD tests for slippage/cost ATTRIBUTION. Written before the implementation.

Attribution is against the DECLARED cost model (spread + commission components the caller
declares). It is NOT a measurement of broker fills and it makes no latency claim.
"""
from __future__ import annotations
import os
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(_HERE)
for _p in (REPO_ROOT, os.path.join(REPO_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# Direct import: a missing module must fail RED for the RIGHT reason (ModuleNotFoundError),
# not silently SKIP. importorskip would hide the whole point of writing this first.
from mql5bots.eval import attribution


# --------------------------------------------------------------- reconciling set
def test_reconciling_set_gives_zero_delta():
    # pnls are DECLARED GROSS; costs are the declared components. net is derived.
    res = attribution.attribute([10.0, -4.0], [1.0, 1.0], [0.5, 0.5])
    assert res["gross"] == pytest.approx(6.0)
    assert res["spread_total"] == pytest.approx(2.0)
    assert res["commission_total"] == pytest.approx(1.0)
    assert res["net"] == pytest.approx(3.0)
    assert res["reconciliation_delta"] == pytest.approx(0.0)


def test_reconciling_set_with_declared_net_gives_zero_delta():
    # A trade may also DECLARE its net. When it agrees with gross - costs the delta is ~0.
    res = attribution.attribute(
        [{"gross": 10.0, "net": 8.5}], [1.0], [0.5]
    )
    assert res["gross"] == pytest.approx(10.0)
    assert res["net"] == pytest.approx(8.5)
    assert res["reconciliation_delta"] == pytest.approx(0.0)


# --------------------------------------------------------------- inconsistent set
def test_inconsistent_set_gives_nonzero_delta():
    # Declared net does NOT equal gross - declared costs: the gap MUST surface, not vanish.
    res = attribution.attribute(
        [{"gross": 10.0, "net": 4.0}], [1.0], [0.5]
    )
    # net - gross + spread_total + commission_total = 4 - 10 + 1 + 0.5 = -4.5
    assert res["reconciliation_delta"] == pytest.approx(-4.5)
    assert res["reconciliation_delta"] != 0.0


def test_nonzero_delta_is_not_swallowed_across_trades():
    res = attribution.attribute(
        [{"gross": 10.0, "net": 8.5}, {"gross": -4.0, "net": 0.0}], [1.0, 1.0], [0.5, 0.5]
    )
    # trade 0 reconciles (0.0); trade 1 does not (0 - (-4) + 1 + 0.5 = 5.5)
    assert res["reconciliation_delta"] == pytest.approx(5.5)
    assert res["reconciliation_delta"] != 0.0


# --------------------------------------------------------------- empty inputs
def test_empty_inputs_return_none_not_zero():
    res = attribution.attribute([], [], [])
    assert res["gross"] is None
    assert res["spread_total"] is None
    assert res["commission_total"] is None
    assert res["net"] is None
    assert res["reconciliation_delta"] is None
    # None is NOT MEASURED -- it is never a zero.
    assert res["gross"] != 0.0
    assert res["reconciliation_delta"] != 0.0


def test_empty_per_trade_is_empty_list():
    assert attribution.per_trade_attribution([], [], []) == []


# --------------------------------------------------------------- per-trade
def test_per_trade_attribution_returns_list_of_dicts():
    rows = attribution.per_trade_attribution([10.0, -4.0], [1.0, 1.0], [0.5, 0.5])
    assert isinstance(rows, list) and len(rows) == 2
    assert all(isinstance(r, dict) for r in rows)
    first = rows[0]
    assert first["gross"] == pytest.approx(10.0)
    assert first["spread"] == pytest.approx(1.0)
    assert first["commission"] == pytest.approx(0.5)
    assert first["net"] == pytest.approx(8.5)
    assert first["reconciliation_delta"] == pytest.approx(0.0)


def test_per_trade_attribution_surfaces_inconsistency():
    rows = attribution.per_trade_attribution(
        [{"gross": 10.0, "net": 4.0}], [1.0], [0.5]
    )
    assert len(rows) == 1
    assert rows[0]["reconciliation_delta"] == pytest.approx(-4.5)


# --------------------------------------------------------------- honesty
def test_docstring_states_no_latency_claim():
    doc = attribution.__doc__ or ""
    assert "no latency claim" in doc
    # and the honesty is repeated on the public functions
    assert "no latency claim" in (attribution.attribute.__doc__ or "")
    assert "no latency claim" in (attribution.per_trade_attribution.__doc__ or "")


def test_docstring_says_declared_not_measured_fills():
    doc = (attribution.__doc__ or "").lower()
    assert "declared" in doc
    assert "broker fills" in doc
