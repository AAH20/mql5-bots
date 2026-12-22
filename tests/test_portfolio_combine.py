"""WAVE_PORTFOLIO unit P2 -- the combinations, and the tests that decide whether they are honest.

WHAT THESE TESTS PIN
--------------------
The three books (equal weight, inverse volatility, best single member) are arithmetic, so the
arithmetic is asserted exactly. The claims that can be faked are not arithmetic, and each of them
has a test here:

1. **Equal weight IS the mean of its members' returns**, on the identical dates. No re-weighting,
   no renormalising, no fill.
2. **Inverse volatility puts the larger weight on the quieter member**, and the weights sum to one,
   with the lookback and the rebalance cadence declared rather than tuned.
3. **The best member is chosen by a DECLARED rule** (highest information ratio on the window), not
   by whichever member makes the combination look good.
4. **A date a member did not measure is DROPPED, never filled with a zero.** A zero is a fabricated
   return.
5. **The portfolio's cost is charged on the UNION of its trades**, so it can never exceed the
   per-sleeve sum, and equals it exactly when no two members hold the same instrument.
6. **A combination that beats its best part only because it trades less is labelled a COST result**,
   and one that beats it with cost removed entirely is labelled a DIVERSIFICATION result. The two
   labels are mutually exclusive and both are derived, never declared.
7. **A combination below its best part is labelled DILUTED, and the member that did it is named.**
8. **`None` is NOT MEASURED, never 0.0** -- a constant return series has no information ratio.
9. **No promise of a positive result**: the module source carries none of the banned wording.
10. **The members reproduce the records they come from**, to full precision, or the combination is
    measuring something other than the books it claims to combine.

Run: env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_portfolio_combine.py -ra
"""
from __future__ import annotations

import datetime as _dt
import math
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (os.path.join(ROOT, "src"), ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from tools import portfolio_combine as pc                                   # noqa: E402

#: The wording the brief forbids in any unit's output. Scanned, not promised.
BANNED = ("ensure", "guarantee", "guaranteed", "ultimate", "absolute alpha", "risk-free")


def _dates(n: int, start: str = "2020-01-01") -> list:
    d = _dt.date.fromisoformat(start)
    return [(d + _dt.timedelta(days=i)).isoformat() for i in range(n)]


def _member(member_id: str, net, *, cost=None, bench=None, dates=None,
            positions=None, family: str = "test") -> "pc.Member":
    """A synthetic member. Its cost is explicit so a test can separate cost from gross."""
    dates = list(dates if dates is not None else _dates(len(net)))
    cost = list(cost if cost is not None else [0.0] * len(net))
    bench = list(bench if bench is not None else [0.0] * len(net))
    return pc.Member(id=member_id, label=member_id, family=family, dates=dates,
                     net=list(net), cost=cost, bench=bench,
                     positions=(tuple(positions) if positions is not None else None),
                     source_record=None, recorded_net_total_return=None)


# --------------------------------------------------------------------------- 1. equal weight

def test_equal_weight_is_the_plain_mean_of_its_members():
    a = _member("a", [0.01, -0.02, 0.03, 0.00])
    b = _member("b", [-0.01, 0.04, 0.01, 0.02])
    dates = pc.align_dates([a, b])
    book = pc.combine([a, b], pc.equal_weights(["a", "b"]), dates)

    assert book["net"] == pytest.approx([0.0, 0.01, 0.02, 0.01], abs=1e-15)
    assert book["n_sessions"] == 4


def test_equal_weight_weights_are_one_share_of_the_roster_each():
    assert pc.equal_weights(["a", "b", "c", "d"]) == {"a": 0.25, "b": 0.25, "c": 0.25, "d": 0.25}


def test_contribution_shares_sum_to_one_and_a_non_contributor_gets_zero_not_a_drop():
    a = _member("a", [0.01, 0.01, 0.01, 0.01])
    b = _member("b", [-0.01, -0.01, -0.01, -0.01])
    dates = pc.align_dates([a, b])
    book = pc.combine([a, b], pc.equal_weights(["a", "b"]), dates)
    rows = {r["member"]: r for r in pc.contributions([a, b], pc.equal_weights(["a", "b"]),
                                                     dates, book)}

    # The book nets to zero, so a SHARE of the net is undefined -- and must be None, not 0.0.
    assert rows["a"]["share_of_book_net_before_netting"] is None
    assert rows["a"]["mean_contribution"] == pytest.approx(0.005, abs=1e-15)
    assert rows["b"]["mean_contribution"] == pytest.approx(-0.005, abs=1e-15)


def test_contribution_shares_are_shares_when_the_book_earns():
    a = _member("a", [0.02, 0.02, 0.02, 0.02])
    b = _member("b", [0.01, 0.01, 0.01, 0.01])
    dates = pc.align_dates([a, b])
    book = pc.combine([a, b], pc.equal_weights(["a", "b"]), dates)
    rows = {r["member"]: r for r in pc.contributions([a, b], pc.equal_weights(["a", "b"]),
                                                     dates, book)}
    assert rows["a"]["share_of_book_net_before_netting"] == pytest.approx(2.0 / 3.0, abs=1e-12)
    assert rows["b"]["share_of_book_net_before_netting"] == pytest.approx(1.0 / 3.0, abs=1e-12)
    assert sum(r["share_of_book_net_before_netting"] for r in rows.values()) == pytest.approx(1.0)


# --------------------------------------------------------------------- 2. inverse volatility

def test_inverse_volatility_puts_the_larger_weight_on_the_quieter_member():
    quiet = _member("quiet", [0.001, -0.001] * 150)
    loud = _member("loud", [0.004, -0.004] * 150)
    dates = pc.align_dates([quiet, loud])
    weights = pc.inverse_volatility_weights([quiet, loud], dates, lookback=20, rebalance=5)
    last = weights[dates[-1]]

    assert last["quiet"] == pytest.approx(4.0 / 5.0, abs=1e-9)
    assert last["loud"] == pytest.approx(1.0 / 5.0, abs=1e-9)
    assert sum(last.values()) == pytest.approx(1.0, abs=1e-12)


def test_inverse_volatility_has_no_book_before_its_lookback_is_full():
    a = _member("a", [0.001, -0.001] * 100)
    b = _member("b", [0.002, -0.002] * 100)
    dates = pc.align_dates([a, b])
    weights = pc.inverse_volatility_weights([a, b], dates, lookback=40, rebalance=10)

    assert all(weights[d] is None for d in dates[:40])
    assert weights[dates[40]] is not None
    book = pc.combine([a, b], pc.inverse_volatility_weights([a, b], dates,
                                                            lookback=40, rebalance=10), dates)
    assert book["n_sessions"] == len(dates) - 40


def test_inverse_volatility_weights_are_held_between_rebalances():
    n = 120
    a = _member("a", [0.001 * (1.0 + i / 40.0) * (1 if i % 2 else -1) for i in range(n)])
    b = _member("b", [0.002 * (1 if i % 2 else -1) for i in range(n)])
    dates = pc.align_dates([a, b])
    weights = pc.inverse_volatility_weights([a, b], dates, lookback=20, rebalance=7)
    rebalances = [i for i in range(len(dates)) if i >= 20 and (i - 20) % 7 == 0]

    # The amplitude of `a` grows, so a book that recomputed every session would move every session.
    for i in range(20, len(dates)):
        latest = max(j for j in rebalances if j <= i)
        assert weights[dates[i]] == weights[dates[latest]], dates[i]
    distinct = {tuple(sorted((k, round(v, 12)) for k, v in weights[dates[j]].items()))
                for j in rebalances}
    assert len(distinct) > 3


# ------------------------------------------------------------------------ 3. the best member

def test_best_member_is_the_highest_information_ratio_by_the_declared_rule():
    good = _member("good", [0.002, 0.001] * 60, bench=[0.0] * 120)
    bad = _member("bad", [-0.002, -0.001] * 60, bench=[0.0] * 120)
    dates = pc.align_dates([good, bad])
    choice = pc.best_member([good, bad], dates)
    assert choice["member"] == "good"
    assert choice["criterion"] == "highest information ratio against the member's own benchmark"


def test_best_member_reraises_when_no_member_can_be_measured():
    flat = _member("flat", [0.0] * 30)
    dates = pc.align_dates([flat])
    with pytest.raises(pc.PortfolioError):
        pc.best_member([flat], dates)


# ------------------------------------------------------------------- 4. missing is not zero

def test_a_date_a_member_did_not_measure_is_dropped_never_filled_with_zero():
    a = _member("a", [0.01, 0.02, 0.03], dates=["2020-01-01", "2020-01-02", "2020-01-03"])
    b = _member("b", [0.05, 0.06], dates=["2020-01-01", "2020-01-03"])
    dates = pc.align_dates([a, b])

    assert dates == ["2020-01-01", "2020-01-03"]
    book = pc.combine([a, b], pc.equal_weights(["a", "b"]), dates)
    # 2020-01-02 is absent for b: the book is 0.02 (mean of 0.01 and 0.03) on the shared dates,
    # and 0.03/0.06 nowhere. A zero fill would have produced 0.01 on the dropped date's neighbour.
    assert book["net"] == pytest.approx([0.03, 0.045], abs=1e-15)


def test_alignment_reports_the_overlap_and_the_window_it_used():
    a = _member("a", [0.01] * 30, dates=_dates(30, "2020-01-01"))
    b = _member("b", [0.01] * 10, dates=_dates(10, "2020-01-21"))
    aligned = pc.alignment([a, b])
    assert aligned["first"] == "2020-01-21"
    assert aligned["last"] == "2020-01-30"
    assert aligned["n_sessions"] == 10
    assert aligned["per_member_sessions"] == {"a": 30, "b": 10}
    assert aligned["dropped"]["a"] == 20
    assert aligned["dropped"]["b"] == 0


# ------------------------------------------------------------------ 5. cost on the UNION

BPS = pc.COST_BPS / 1e4


def test_union_cost_never_exceeds_the_per_sleeve_sum():
    # a: +1.0 held, then flat -- one entry, one exit.  b: -0.5 held, then flat.
    a = _member("a", [0.0] * 5, cost=[BPS, 0.0, 0.0, BPS, 0.0],
                positions=[{"EQ:X": 1.0}] * 3 + [{"EQ:X": 0.0}] * 2)
    b = _member("b", [0.0] * 5, cost=[0.5 * BPS, 0.0, 0.0, 0.5 * BPS, 0.0],
                positions=[{"EQ:X": -0.5}] * 3 + [{"EQ:X": 0.0}] * 2)
    dates = pc.align_dates([a, b])
    union = pc.union_cost([a, b], pc.equal_weights(["a", "b"]), dates)

    # Half-funded each, the two oppose: the merged book holds 0.25 and unwinds 0.25 once, where
    # the sleeves unwound 1.0 + 0.5 of notional. The window's first session is excluded from both
    # (the positions were already held when it opened), so only the interior trade is counted.
    assert union["turnover"] == pytest.approx([0.0, 0.0, 0.0, 0.25, 0.0], abs=1e-12)
    assert union["sleeve_turnover"] == pytest.approx(0.75, abs=1e-12)
    assert sum(union["turnover"]) <= union["sleeve_turnover"] + 1e-12
    assert union["netted_spaces"] == ["EQ"]
    assert sum(union["cost"]) == pytest.approx(0.25 * BPS, rel=1e-12)


def test_union_cost_equals_the_sleeve_sum_when_members_hold_different_instruments():
    a = _member("a", [0.0] * 4, cost=[BPS, 0.0, BPS, 0.0],
                positions=[{"EQ:X": 1.0}] * 2 + [{"EQ:X": 0.0}] * 2)
    b = _member("b", [0.0] * 4, cost=[BPS, 0.0, BPS, 0.0],
                positions=[{"FX:EURUSD": 1.0}] * 2 + [{"FX:EURUSD": 0.0}] * 2)
    dates = pc.align_dates([a, b])
    union = pc.union_cost([a, b], pc.equal_weights(["a", "b"]), dates)

    # Nothing to net: the union is the sum of the sleeves, to the digit.
    assert union["turnover"] == pytest.approx([0.0, 0.0, 1.0, 0.0], abs=1e-12)
    assert sum(union["turnover"]) == pytest.approx(union["sleeve_turnover"], abs=1e-12)
    assert union["netted_spaces"] == []


def test_union_cost_reports_not_measured_when_a_member_exposes_no_positions():
    a = _member("a", [0.0] * 5, cost=[0.002] * 5, positions=[{"EQ:X": 1.0}] * 5)
    b = _member("b", [0.0] * 5, cost=[0.001] * 5)
    dates = pc.align_dates([a, b])
    union = pc.union_cost([a, b], pc.equal_weights(["a", "b"]), dates)
    assert union["cost"] is None
    assert "b" in union["not_measured_reason"]


def test_the_book_charges_the_union_cost_when_it_is_measurable():
    a = _member("a", [0.0] * 5, cost=[BPS, 0.0, 0.0, BPS, 0.0],
                positions=[{"EQ:X": 1.0}] * 3 + [{"EQ:X": 0.0}] * 2)
    b = _member("b", [0.0] * 5, cost=[0.5 * BPS, 0.0, 0.0, 0.5 * BPS, 0.0],
                positions=[{"EQ:X": -0.5}] * 3 + [{"EQ:X": 0.0}] * 2)
    dates = pc.align_dates([a, b])
    book = pc.combine([a, b], pc.equal_weights(["a", "b"]), dates)

    # The members' own costs are 1.0 and 0.5 of notional at the exit, half-funded: 1.5 bps units.
    # The merged book unwinds 0.25 of notional once, so it pays a quarter of one leg.
    assert book["cost_convention"] == "union_of_trades"
    assert book["cost_drag_per_sleeve"] == pytest.approx(1.5 * BPS, rel=1e-12)
    assert book["cost_drag"] == pytest.approx(0.25 * BPS, rel=1e-12)
    assert book["cost_drag"] < book["cost_drag_per_sleeve"]


def test_a_member_whose_positions_do_not_reproduce_its_cost_makes_the_union_not_measured():
    """A band book's held weights are not what its engine charged. The union is NOT approximated."""
    honest = _member("honest", [0.0] * 5, cost=[BPS, 0.0, BPS, 0.0, 0.0],
                     positions=[{"EQ:X": 1.0}] * 2 + [{"EQ:X": 0.0}] * 3)
    # Its cost is twice what its own positions imply -- an engine that charged something extra.
    odd = _member("odd", [0.0] * 5, cost=[2 * BPS, 0.0, 2 * BPS, 0.0, 0.0],
                  positions=[{"EQ:X": 1.0}] * 2 + [{"EQ:X": 0.0}] * 3)
    dates = pc.align_dates([honest, odd])
    book = pc.combine([honest, odd], pc.equal_weights(["honest", "odd"]), dates)

    assert book["cost_convention"] == "per_sleeve_sum"
    assert "odd" in book["union_not_measured_reason"]
    reconciles = {r["member"]: r["reconciles"] for r in book["cost_reconciliation"]}
    assert reconciles == {"honest": True, "odd": False}


# ---------------------------------------------------- 6/7. which claim the improvement is

def test_the_label_is_derived_from_the_two_comparisons_and_never_declared():
    """COST means: beats its best part at the measured cost, and NOT once cost is removed."""
    assert pc.attribution_label(True, False) == "COST"
    assert pc.attribution_label(True, True) == "DIVERSIFICATION"
    assert pc.attribution_label(False, True) == "DILUTED"
    assert pc.attribution_label(False, False) == "DILUTED"


def test_the_label_refuses_an_unmeasured_comparison():
    with pytest.raises(pc.PortfolioError):
        pc.attribution_label(None, True)
    with pytest.raises(pc.PortfolioError):
        pc.attribution_label(True, None)


def test_a_combination_that_beats_its_best_part_with_cost_removed_is_labelled_diversification():
    """Offsetting — not cancelling — patterns: the blend is smoother than either member."""
    n = 40
    a_net = [0.012 if i % 2 == 0 else -0.008 for i in range(n)]
    b_net = [-0.006 if i % 2 == 0 else 0.010 for i in range(n)]
    a = _member("a", a_net, bench=[0.0] * n)
    b = _member("b", b_net, bench=[0.0] * n)
    dates = pc.align_dates([a, b])
    weights = pc.equal_weights(["a", "b"])
    book = pc.combine([a, b], weights, dates)

    ratio = pc.attribution(book, members=[a, b], weights=weights, dates=dates,
                           best=pc.best_member([a, b], dates))
    assert ratio["label"] == "DIVERSIFICATION"
    assert ratio["beats_best_member_with_cost_removed"] is True


def test_a_combination_below_its_best_part_is_labelled_diluted_and_names_the_member():
    n = 30
    champion = _member("champion", [0.010, 0.012] * 15, bench=[0.0] * n)
    anchor = _member("anchor", [-0.020, -0.018] * 15, bench=[0.0] * n)
    dates = pc.align_dates([champion, anchor])
    weights = pc.equal_weights(["champion", "anchor"])
    book = pc.combine([champion, anchor], weights, dates)

    ratio = pc.attribution(book, members=[champion, anchor], weights=weights, dates=dates,
                           best=pc.best_member([champion, anchor], dates))
    assert ratio["label"] == "DILUTED"
    assert ratio["beats_best_member_at_measured_cost"] is False
    assert ratio["diluting_member"] == "anchor"
    assert ratio["best_member"] == "champion"


def test_attribution_never_claims_a_label_it_did_not_measure():
    a = _member("a", [0.0] * 20, bench=[0.0] * 20)
    b = _member("b", [0.0] * 20, bench=[0.0] * 20)
    dates = pc.align_dates([a, b])
    weights = pc.equal_weights(["a", "b"])
    book = pc.combine([a, b], weights, dates)
    with pytest.raises(pc.PortfolioError):
        pc.attribution(book, members=[a, b], weights=weights, dates=dates, best=None)


# ------------------------------------------------------------------- 8. None is not zero

def test_a_constant_series_has_no_information_ratio_and_reports_none_not_zero():
    flat = _member("flat", [0.0] * 40, bench=[0.0] * 40)
    dates = pc.align_dates([flat])
    assert pc.information_ratio([0.0] * 40, [0.0] * 40) is None
    assert pc.metrics(flat.net, flat.bench)["information_ratio"] is None
    assert pc.metrics(flat.net, flat.bench)["n_sessions"] == 40


def test_a_zero_volatility_member_gets_no_inverse_volatility_weight():
    quiet = _member("quiet", [0.0] * 60)
    loud = _member("loud", [0.004, -0.004] * 30)
    dates = pc.align_dates([quiet, loud])
    weights = pc.inverse_volatility_weights([quiet, loud], dates, lookback=20, rebalance=5)
    # A zero-volatility series carries infinite inverse-variance weight, which is not a weight to
    # hand a member that earned nothing -- the book reports NOT MEASURED rather than 100% on it.
    assert weights[dates[-1]] is None


# ------------------------------------------------------------------ 9. no promise of a result

def test_the_module_source_carries_none_of_the_banned_wording():
    with open(pc.__file__, encoding="utf-8") as handle:
        source = handle.read().lower()
    for word in BANNED:
        assert word not in source, word


def test_the_members_outside_the_combination_are_named_with_a_reason():
    """An omission that is not written down is indistinguishable from one nobody noticed."""
    record_schema = pc.record_schema()
    assert "candidates_not_in_the_combination" in record_schema
    assert "cross_reference_to_P1" in record_schema


def test_the_record_schema_has_no_field_promising_a_positive_result():
    schema = pc.record_schema()
    blob = repr(schema).lower()
    for word in BANNED:
        assert word not in blob, word


# ------------------------------------------------------- 10. the members are the records

def test_a_market_neutral_member_is_benchmarked_to_cash_not_to_buy_and_hold():
    """A dollar-neutral book has no net exposure: buy-and-hold of one leg is a category error."""
    neutral = [{"EQ:X": 0.5, "EQ:Y": -0.5}] * 4
    primary, secondary, kind, exposure = pc.exposure_matched_benchmarks(
        neutral, [0.0] * 4, [0.01, 0.02, 0.03, 0.04])

    assert kind == "cash"
    assert primary == (0.0, 0.0, 0.0, 0.0)
    assert secondary == (0.01, 0.02, 0.03, 0.04)
    assert exposure == pytest.approx(0.0)


def test_a_directional_member_is_benchmarked_to_buy_and_hold():
    directional = [{"NASDAQ": 1.0}] * 3 + [{"NASDAQ": 0.0}] * 1
    primary, secondary, kind, exposure = pc.exposure_matched_benchmarks(
        directional, [0.0] * 4, [0.01, 0.02, 0.03, 0.04])

    assert kind == "buy_and_hold"
    assert primary == (0.01, 0.02, 0.03, 0.04)
    assert secondary == (0.0, 0.0, 0.0, 0.0)
    assert exposure == pytest.approx(0.75)


def test_contributions_sum_to_the_book_they_decompose():
    n = 30
    a = _member("a", [0.004, 0.001] * 15, cost=[0.0005] * n)
    b = _member("b", [0.001, 0.003] * 15, cost=[0.0002] * n)
    dates = pc.align_dates([a, b])
    weights = pc.equal_weights(["a", "b"])
    book = pc.combine([a, b], weights, dates)
    rows = pc.contributions([a, b], weights, dates, book)

    assert sum(r["share_of_book_net_before_netting"] for r in rows) == pytest.approx(1.0)
    assert sum(r["total_contribution"] for r in rows) == pytest.approx(
        sum(book["net_sleeve"]), rel=1e-12)


@pytest.mark.integration
def test_the_two_cheapest_members_reproduce_their_own_records():
    """A combination of books that are not the books it claims is a measurement of nothing."""
    if not os.path.isdir(pc.UNIVERSE_DIR):
        pytest.skip("the 48-name corpus is not on this machine")
    if not os.path.isfile(os.path.join(pc.SHAPE_DATA, "DEXUSEU.csv")):
        pytest.skip("the cached FRED series are not on this machine")

    members = pc.load_members(only=("S2", "S1"))
    for member in members:
        assert member.recorded_net_total_return is not None
        assert member.net_total_in(member.reproduction_window) == pytest.approx(
            member.recorded_net_total_return, rel=1e-12, abs=1e-12)
