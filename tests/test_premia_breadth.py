"""WAVE_PREMIA unit M1 -- the BREADTH measurements, pinned where they can go wrong.

WHAT THIS FILE IS FOR
---------------------
M1 answers one question: is the momentum failure the SIGNAL or the BREADTH? That answer rests on
four measurements, and each of them can silently degrade into a claim it does not support:

* the **baseline reproduction** -- if the same engine on the same corpus does not reproduce the
  recorded reading to full precision, every later comparison is against an unknown book;
* the **breadth table** -- if a row loses its second benchmark, or its window, or the cost it was
  charged, a reader cannot tell a size effect from a horizon effect from a cost effect;
* the **effective cross-section** -- the panel is called a "48-name cross-section" throughout the
  programme, and if that phrase is taken at face value nobody measures how many names were
  actually ranked at each rebalance;
* the **survivorship audit** -- where the temptation is to write ``0`` for a bias that was never
  measured. A ``0`` there reads as "no bias"; the truth is that the panel contains no delisting
  observation at all, which is NOT MEASURED.

The tests below are relationships and identities, not frozen readings of today's corpus: a
marginal distribution that moved because the data changed should not go red, but a broken identity
should. The two exceptions are the recorded-baseline reproduction and the ranking distribution,
both of which are assertions about THIS corpus and are labelled as such.

Run: env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_premia_breadth.py -ra
"""
from __future__ import annotations

import json
import math
from typing import Dict, Mapping

import pytest

from mql5bots.premia import breadth


# --------------------------------------------------------------------------- fixtures

@pytest.fixture(scope="module")
def record():
    """The whole M1 record, measured once. NOT written to disk by this file."""
    return breadth.run_breadth()


@pytest.fixture(scope="module")
def rows(record):
    return record["breadth"]["rows"]


# --------------------------------------------------------------------------- the declared rule

def test_the_rule_at_48_names_is_the_rule_the_candidate_actually_ran():
    """A size sweep only holds the RULE constant if each size keeps the same side fraction.

    At 48 names the declared fraction must land exactly on the 10-per-side the retired candidate
    used (``out/wave_shape/S2.json :: params.n_side``), otherwise the N=48 row is a different
    rule from the one whose failure M1 exists to explain.
    """
    from mql5bots.shape import cross_sectional as xs

    assert breadth.n_side_for(48) == 10
    assert breadth.n_side_for(48) == xs.N_SIDE
    assert breadth.n_side_for(10) == 2
    assert breadth.n_side_for(20) == 4
    assert breadth.n_side_for(30) == 6


def test_no_size_is_asked_for_more_names_than_it_has():
    """Both sides must fit: ``2 * n_side <= N`` at every declared size, and at least one name."""
    for n in breadth.UNIVERSE_SIZES:
        side = breadth.n_side_for(n)
        assert side >= 1, n
        assert 2 * side <= n, (n, side)


def test_nested_universes_are_actually_nested():
    """Top 10 must be a SUBSET of top 20, which is a subset of top 30, which is a subset of all 48.

    A sweep whose sizes are not nested compares different name sets at every size, so a movement
    in the reading could be composition rather than size -- the confound this file exists to keep
    visible.
    """
    panel = breadth.load_panel()
    volumes = breadth.dollar_volume_medians()
    vols = breadth.realized_volatilities(panel["prices"])
    symbols = sorted(panel["prices"])

    for order in breadth.ORDERINGS:
        sets = breadth.nested_universes(order, volumes, vols, symbols)
        assert len(sets[10]) == 10 and len(sets[20]) == 20
        assert len(sets[30]) == 30 and len(sets[48]) == 48
        assert set(sets[10]) <= set(sets[20]) <= set(sets[30]) <= set(sets[48])
        assert set(sets[48]) == set(symbols)
        # the prefix property: size k is exactly the first k names of the ordering
        ordered = breadth.order_symbols(order, volumes, vols, symbols)
        for k in breadth.UNIVERSE_SIZES:
            assert sets[k] == ordered[:k]


def test_the_two_liquidity_orderings_are_reverses_of_each_other():
    """A descending and an ascending sort of the same key must be exact reverses.

    If they are not, one of them is sorting a different quantity and the 'liquidity axis' in the
    table is two axes wearing one name.
    """
    panel = breadth.load_panel()
    volumes = breadth.dollar_volume_medians()
    vols = breadth.realized_volatilities(panel["prices"])
    symbols = sorted(panel["prices"])

    desc = breadth.order_symbols("liquidity_desc", volumes, vols, symbols)
    asc = breadth.order_symbols("liquidity_asc", volumes, vols, symbols)
    assert desc == list(reversed(asc))


# --------------------------------------------------------------------------- the baseline

def test_the_full_universe_reading_reproduces_the_recorded_one_exactly(record):
    """The N=48 row must BE the recorded reading -- every figure, not approximately.

    This is the reproduction step the backtesting protocol requires before any change is measured:
    the same engine, the same declared parameters, the same corpus. A near-miss here means the
    breadth table is anchored to a book nobody has measured.
    """
    base = record["baseline"]
    assert base["reproduced_exactly"] is True
    got, want = base["reproduced"], base["recorded"]

    for key in ("annualized_sharpe", "information_ratio_cash", "information_ratio_buyhold",
                "gross_total_return", "net_total_return", "turnover_total", "cost_drag",
                "n_observations", "rebalances", "window"):
        assert got[key] == want[key], key


def test_the_baseline_names_the_record_it_reproduces(record):
    """A reproduction is only checkable if the record it reproduces is named, with its reading."""
    base = record["baseline"]
    assert base["source"] == "out/wave_control/C1.json"
    assert base["recorded"]["annualized_sharpe"] == pytest.approx(0.12963059890332906, abs=0.0)
    assert base["recorded"]["information_ratio_buyhold"] == pytest.approx(-0.9261864575113763,
                                                                        abs=0.0)


def test_the_two_earlier_readings_of_this_book_are_both_reported_with_their_mechanism(record):
    """Three readings of one book exist and a reader must not be handed one unlabelled.

    ``out/wave_shape/S2.json`` holds the defect-era figures, ``out/wave_control/C1.json`` the
    repaired-corpus figures, and this record re-measures the repaired corpus. The brief cites the
    second and attributes it to the first, so the record states which is which.
    """
    sup = record["baseline"]["superseded_and_earlier_readings"]
    assert sup["out/wave_shape/S2.json"]["annualized_sharpe"] == pytest.approx(0.0814780942001064,
                                                                             abs=1e-15)
    assert sup["out/wave_control/C1.json"]["annualized_sharpe"] == pytest.approx(
        0.12963059890332906, abs=1e-15)
    for name, block in sup.items():
        assert block["mechanism"], name
        assert block["label"] in ("SUPERSEDED", "CURRENT", "READ_HERE")


def test_every_ordering_ends_at_the_same_full_universe_reading(rows):
    """The N=48 row is ONE book, so all five orderings must be identical there.

    An identity, and a live check on the ordering code: if 'liquidity_desc' and 'alphabetical'
    disagree at 48 names, they are not describing the same universe.
    """
    at48 = [r for r in rows if r["n_symbols"] == 48]
    assert len(at48) == len(breadth.ORDERINGS)
    first = at48[0]["own_window"]
    for r in at48[1:]:
        for key in ("information_ratio_cash", "information_ratio_buyhold", "gross_total_return",
                    "net_total_return", "n_sessions", "window"):
            assert r["own_window"][key] == first[key], (r["ordering"], key)


# --------------------------------------------------------------------------- the table

def test_every_row_reports_both_information_ratios_beside_its_spread(rows):
    """A spread without its IR is half a reading, and a market-neutral book owes BOTH benchmarks.

    Cash is the exposure-matched one; buy-and-hold of the same universe is the harder one. A row
    that carries one and not the other is the failure this assertion exists to prevent.
    """
    assert len(rows) == len(breadth.ORDERINGS) * len(breadth.UNIVERSE_SIZES)
    for r in rows:
        for window in ("own_window", "common_window"):
            w = r[window]
            assert w is not None, (r["ordering"], r["n_symbols"], window)
            assert w["information_ratio_cash"] is not None, r
            assert w["information_ratio_buyhold"] is not None, r
            assert w["gross_total_return"] is not None and w["net_total_return"] is not None, r
            assert w["annualized_sharpe"] is not None, r
            assert w["n_sessions"] > 0 and w["window"], r


def test_a_market_neutral_row_reports_the_cash_ratio_as_its_own_sharpe(rows):
    """Cash earns nothing, so the IR against it IS the Sharpe. Pinned as an identity.

    It also proves the cash series is a genuine zero series rather than a mislabelled benchmark:
    any drift in it would break this equality.
    """
    for r in rows:
        w = r["own_window"]
        assert w["information_ratio_cash"] == pytest.approx(w["annualized_sharpe"], abs=1e-12), r


def test_every_row_carries_the_cost_it_was_actually_charged(rows):
    """The cost must be the recorded measured figure, applied to THAT basket's traded notional.

    ``cost_drag == bps/1e4 * turnover`` is the engine's own identity. Asserting it row by row
    catches a table where one basket was charged at a different rate and nothing said so.
    """
    for r in rows:
        c = r["cost"]
        assert c["bps_per_change"] == breadth.COST_BPS
        assert c["turnover_total"] > 0
        assert c["cost_drag"] == pytest.approx(c["bps_per_change"] / 1e4 * c["turnover_total"],
                                               rel=0.0, abs=1e-12), r
        assert c["per_basket_cost_is"] == "NOT MEASURED"


def test_the_common_window_is_identical_on_every_row(rows, record):
    """The sizes do not share a start date, so a size effect read off own windows is confounded
    with the horizon. Every row therefore also carries a reading on ONE declared span."""
    cw = record["breadth"]["common_window"]
    assert cw["n_sessions"] > 0 and cw["first"] <= cw["last"]
    for r in rows:
        w = r["common_window"]
        assert w["n_sessions"] == cw["n_sessions"], r["ordering"]
        assert w["window"] == "%s..%s" % (cw["first"], cw["last"]), r["ordering"]


def test_the_confound_the_common_window_removes_is_present_in_the_own_window_readings(rows):
    """If every row happened to share a window the confound would not exist and the second table
    would be decoration. At least two rows must differ from the common span."""
    windows = {"%s..%s" % (r["own_window"]["first"], r["own_window"]["last"]) for r in rows}
    assert len(windows) > 1


def test_the_size_and_composition_comparison_is_derived_from_the_rows(rows, record):
    """The record's headline comparison must be recomputable from its own table.

    Pooled mean IR by size, and the range across orderings at each size, are arithmetic on the
    rows. Deriving them here is what stops a handwritten summary drifting from the measurements.
    """
    block = record["breadth"]["size_and_composition"]
    pooled = {}
    spread = {}
    for n in breadth.UNIVERSE_SIZES:
        vals = [r["common_window"]["information_ratio_cash"] for r in rows
                if r["n_symbols"] == n]
        pooled[n] = sum(vals) / len(vals)
        spread[n] = max(vals) - min(vals)

    for n in breadth.UNIVERSE_SIZES:
        assert block["pooled_mean_information_ratio_cash"][str(n)] == pytest.approx(pooled[n],
                                                                                   abs=1e-12)
        assert block["range_across_orderings"][str(n)] == pytest.approx(spread[n], abs=1e-12)

    # THE FINDING, as a relationship: at the smallest size the choice of WHICH names moves the
    # reading by more than the whole size axis does at its widest.
    size_axis = max(pooled.values()) - min(pooled.values())
    assert spread[10] > size_axis, (spread[10], size_axis)


def test_the_ordering_count_is_consistent_with_the_verdict_text(record, rows):
    """The verdict states how many orderings got WORSE as the universe grew. That count must be
    the one the rows support, or the prose is an opinion."""
    def ir(order, n):
        for r in rows:
            if r["ordering"] == order and r["n_symbols"] == n:
                return r["common_window"]["information_ratio_cash"]
        raise AssertionError((order, n))

    worse = sum(1 for o in breadth.ORDERINGS if ir(o, 48) < ir(o, 10))
    v = record["verdict"]
    assert v["orderings_where_the_full_universe_is_worse_than_ten_names"] == worse
    assert 0 <= worse <= len(breadth.ORDERINGS)


def test_every_row_also_reports_the_long_leg_control(rows):
    """RULE 1 from the other side: the directional control for a long/short book is buying and
    holding the leg it was LONG. A row carrying only the universe benchmark leaves 'did the short
    leg add anything?' unanswered, which is exactly the question the IS literature is about."""
    for r in rows:
        for window in ("own_window", "common_window"):
            w = r[window]
            assert w["information_ratio_long_leg"] is not None, (r["ordering"], r["n_symbols"])
            assert w["long_leg_buyhold_total_return"] is not None, r


def test_the_long_leg_control_out_earns_the_universe_on_the_full_panel(rows):
    """At 48 names the control must beat the equal-weight average: it holds the top quintile by
    trailing return, so a long leg that UNDER-returned the average would be measuring a different
    basket, or weights that are not what the engine held.

    Restricted to the full panel deliberately: on a 10-name subset the 'top quintile' is two names
    and either sign is noise, and the record does not claim otherwise.
    """
    at48 = [r for r in rows if r["n_symbols"] == 48]
    assert at48
    for r in at48:
        for window in ("own_window", "common_window"):
            w = r[window]
            assert w["long_leg_buyhold_total_return"] > w["buyhold_total_return"], (
                r["ordering"], window)
            assert w["information_ratio_long_leg"] < w["information_ratio_buyhold"], (
                r["ordering"], window)


def test_the_record_carries_a_generated_table_of_the_sweep(record, rows):
    """The parent wave and M3 need this table, and a hand-typed copy would be a second source of
    truth. It must be GENERATED from the rows -- so every ordering and every size appears, and the
    pooled line matches the measurements."""
    table = record["breadth"]["table_markdown"]
    for r in rows:
        assert "| %s | %d |" % (r["ordering"], r["n_symbols"]) in table, r["ordering"]
    pooled = record["breadth"]["size_and_composition"]["pooled_mean_information_ratio_cash"]
    for size, value in pooled.items():
        assert "%s -> %+.4f" % (size, value) in table
    assert "IR vs long leg" in table and "IR vs cash" in table and "IR vs universe" in table


# --------------------------------------------------------------------------- power

def test_the_paired_difference_reports_an_interval_and_does_not_claim_a_sign():
    """A difference between two readings is not established because it is non-zero.

    The bootstrap must return an interval that brackets its own point estimate, and the record
    must say whether the interval excludes zero rather than asserting a direction.
    """
    block = breadth.run_breadth()["breadth"]["paired_difference_ten_minus_forty_eight"]
    assert block["ci95"][0] <= block["point"] <= block["ci95"][1]
    assert block["share_of_draws_positive"] is not None
    assert block["interval_excludes_zero"] == (block["ci95"][0] > 0.0 or block["ci95"][1] < 0.0)


def test_the_bootstrap_is_deterministic_and_reproduces_the_series_own_sharpe():
    """Same seed, same numbers -- otherwise nothing in the record is reproducible. And the point
    estimate must be the series' own Sharpe, not a bootstrap mean wearing its name."""
    panel = breadth.load_panel()
    symbols = sorted(panel["prices"])
    reading = breadth.measure_universe(panel["prices"], symbols[:20], n_side=4)
    a = breadth.block_bootstrap_ir(reading["net_series"])
    b = breadth.block_bootstrap_ir(reading["net_series"])
    assert a == b
    assert a["point"] == pytest.approx(reading["annualized_sharpe"], abs=1e-12)
    assert a["ci95"][0] < a["point"] < a["ci95"][1]


# --------------------------------------------------------------------------- the cross-section

def test_the_effective_cross_section_is_smaller_than_the_symbol_count(record):
    """The panel is described everywhere as a 48-name cross-section. Measured per rebalance it is
    not: names enter at their own IPO and need a full trailing window before they can be ranked.

    Pinned as a relationship ('the effective cross-section is smaller than the symbol count'), not
    as a frozen median, so a corpus change moves the number without breaking the claim.
    """
    eff = record["effective_cross_section"]
    assert eff["n_symbols"] == 48
    assert eff["n_rebalances"] > 0
    assert eff["ranked_median"] < 48
    assert 0.0 < eff["share_of_rebalances_below_48"] <= 1.0
    assert eff["share_of_rebalances_below_48"] > 0.5
    assert eff["ranked_max"] <= 48
    assert eff["ranked_min"] >= 1
    assert eff["first_rebalance_with_all_48_ranked"] is not None
    assert eff["first_rebalance_with_all_48_ranked"] > eff["first_rebalance"]


def test_the_effective_cross_section_names_what_the_concentration_implies(record):
    """At 10 names per side against a median of ~27 ranked names, the book held a far larger
    share of the panel than a 'top quintile' implies. That has to be said, not left to be noticed.
    """
    eff = record["effective_cross_section"]
    assert eff["share_of_panel_in_the_book_at_the_median"] is not None
    assert 0.0 < eff["share_of_panel_in_the_book_at_the_median"] <= 1.0
    assert eff["implication"]


# --------------------------------------------------------------------------- the signal

def test_the_rank_ic_is_reported_with_its_interval_and_derives_its_own_significance(record):
    """The rank IC is the best-powered cross-sectional test this panel can supply: one observation
    per non-overlapping 21-session window, rather than 9,569 overlapping daily returns.

    Its significance must be DERIVED from its interval, so a point estimate of +0.02 cannot be
    reported as a finding.
    """
    ic = record["rank_ic"]
    assert ic["n_windows"] > 100
    assert ic["mean"] is not None and ic["sd"] is not None
    assert ic["ci95"][0] < ic["mean"] < ic["ci95"][1]
    assert ic["significant_at_5_percent"] == (ic["ci95"][0] > 0.0 or ic["ci95"][1] < 0.0)
    assert ic["what_this_is_not"]


def test_the_rank_ic_windows_do_not_overlap():
    """Overlapping forward windows would inflate the t-statistic by roughly sqrt(252/21). The
    measurement is only worth quoting if its windows are disjoint."""
    panel = breadth.load_panel()
    ic = breadth.rank_ic(panel["prices"])
    assert ic["horizon_sessions"] == breadth.REBALANCE_SESSIONS
    assert ic["spacing_sessions"] >= ic["horizon_sessions"]


def test_the_spread_decomposition_reconciles_to_the_book_it_decomposes():
    """Long leg + short leg must equal the book's own gross series. Without this the legs are a
    second implementation of the P&L rather than a decomposition of the first."""
    block = breadth.run_breadth()["spread_decomposition"]
    assert block["max_abs_reconciliation_error"] < 1e-12
    assert block["long_leg_annualized_return"] is not None
    assert block["short_leg_annualized_contribution"] is not None
    assert block["gross_spread_annualized"] == pytest.approx(
        block["long_leg_annualized_return"] + block["short_leg_annualized_contribution"],
        abs=1e-12)


def test_the_measured_short_leg_sign_drives_the_sentence_that_describes_it(record):
    """The prose must follow the MEASURED sign of the short leg, not an assumption about it.

    A short leg whose contribution is negative means the names ranked as losers went on winning and
    the short side cost the book money. Claiming 'both legs contributed' there would be the same
    defect as a fabricated number, only in words.
    """
    block = record["spread_decomposition"]
    short_leg = block["short_leg_annualized_contribution"]
    sentence = record["verdict"]["the_signal_finding"]
    assert short_leg is not None
    if short_leg < 0.0:
        assert "SUBTRACTED" in sentence
        assert "both legs contributed" not in sentence
    else:
        assert "both legs contributed" in sentence


def test_the_survivorship_link_to_the_short_leg_is_labelled_inferred(record):
    """The audit and the legs are two measurements; the LINK between them is an inference. It must
    be labelled as one, and it must not be turned into evidence for a positive short leg."""
    check = record["survivorship"]["measured_cross_check"]
    assert check["short_leg_annualized_contribution"] is not None
    assert check["long_leg_annualized_return"] is not None
    assert "INFERRED" in check["label"]
    assert "not evidence" in check["what_it_shows"]


# --------------------------------------------------------------------------- survivorship

def test_survivorship_is_measured_as_zero_attrition_not_assumed(record):
    """Every name in the corpus is still listed at the fetch date. That is a MEASURED fact from
    the corpus's own manifest, and it is what makes the panel a survivor set."""
    s = record["survivorship"]
    assert s["n_symbols"] == 48
    assert s["n_symbols_whose_history_ends_before_the_panel_end"] == 0
    assert s["attrition"] == "0 of 48"
    assert s["exits_named"] == []


def test_the_exclusion_of_delisted_names_is_observable_as_an_absence(record):
    """It IS observable that no delisted name is present -- the panel has no exit event at all.
    The record must say which sense of 'observable' it means."""
    s = record["survivorship"]
    assert s["observable_as"].startswith("an ABSENCE -- zero exits in the corpus's own coverage "
                                         "manifest")
    assert s["not_observable_as"]


def test_the_magnitude_of_the_survivorship_bias_is_not_measured_rather_than_zero(record):
    """There is no delisting return anywhere in the panel, so the size of the bias cannot be
    measured. ``0`` here would read as 'no bias', which is the opposite of the finding."""
    s = record["survivorship"]
    assert s["delisting_returns_available"] == 0
    assert s["magnitude_of_the_bias"] is None
    assert s["magnitude_of_the_bias"] != 0.0
    assert s["direction_of_the_bias"]


def test_the_audit_separates_what_the_data_supplies_from_what_is_inferred(record):
    """The zero-attrition count is FETCHED; the direction of the bias is INFERRED from the
    literature and the mechanism. The record must not put them in one bucket."""
    s = record["survivorship"]
    assert s["labels"]["fetched"]
    assert s["labels"]["inferred"]
    assert "delisting" in " ".join(s["labels"]["not_measured"]).lower()


# --------------------------------------------------------------------------- the contract

def test_a_basket_that_cannot_fill_both_sides_is_not_measured_never_zero():
    """Two names cannot fill a book of two per side. The reading must be None, not a P&L of 0.0.

    A synthetic three-session panel: machinery only. It says nothing about any market, and it is
    here because ``0.00%`` and NOT MEASURED look identical in a table and mean opposite things.
    """
    prices = {
        "A": {"2020-01-01": 10.0, "2020-01-02": 11.0, "2020-01-03": 12.0},
        "B": {"2020-01-01": 10.0, "2020-01-02": 9.0, "2020-01-03": 8.0},
    }
    reading = breadth.measure_universe(prices, ["A", "B"], n_side=2)
    assert reading["book_formed"] is False
    assert reading["net_total_return"] is None
    assert reading["net_total_return"] != 0.0
    assert reading["annualized_sharpe"] is None
    assert reading["information_ratio_cash"] is None


def _synthetic_panel(n_sessions: int, drifts: Mapping[str, float]) -> Dict[str, Dict[str, float]]:
    """A deterministic weekday panel: machinery only, no market content.

    Long enough to carry a full trailing window, because a ranking needs ``lookback + 1`` sessions
    before a single name is rankable and a book that never forms would test the wrong branch.
    """
    import datetime as _dt

    days = []
    cursor = _dt.date(2020, 1, 1)
    while len(days) < n_sessions:
        if cursor.weekday() < 5:
            days.append(cursor.isoformat())
        cursor += _dt.timedelta(days=1)
    out = {}
    for name, drift in drifts.items():
        close = 10.0
        series = {}
        for i, day in enumerate(days):
            series[day] = close
            close *= (1.0 + drift + (0.01 if i % 7 == 3 else -0.004))
        out[name] = series
    return out


def test_a_book_that_forms_reports_its_own_formation():
    """The complement: a panel that CAN fill two per side must be measured, not reported empty."""
    prices = _synthetic_panel(300, {"A": 0.004, "B": 0.002, "C": -0.002, "D": -0.004})
    reading = breadth.measure_universe(prices, ["A", "B", "C", "D"], n_side=2)
    assert reading["book_formed"] is True
    assert reading["net_total_return"] is not None
    assert reading["n_side"] == 2
    assert reading["information_ratio_cash"] is not None


def test_write_record_refuses_to_write_without_a_declared_path(record):
    """A writer that defaults to the delivered record rewrites the evidence on every test run.

    Asserted on the SIGNATURE rather than by making the call: the suite's own scan
    (``test_cross_sectional.py :: test_no_test_in_the_suite_writes_a_delivered_record``) refuses ANY
    path-less ``write_record(...)`` in ``tests/``, and that guard is right -- a test that reaches the
    delivered file by accident is the defect it exists to stop. Checking the signature proves the
    path cannot be defaulted at all, which is stronger than proving one call raises.
    """
    import inspect

    parameter = inspect.signature(breadth.write_record).parameters["path"]
    assert parameter.default is inspect.Parameter.empty, "path must not have a default"
    assert parameter.kind is inspect.Parameter.KEYWORD_ONLY, "path must be keyword-only"


def test_write_record_round_trips_to_a_declared_path(record, tmp_path):
    target = tmp_path / "M1.json"
    path = breadth.write_record(record, path=str(target))
    with open(path, "r", encoding="utf-8") as handle:   # no leaked handle: filterwarnings=error
        body = json.loads(handle.read())
    assert body["unit"] == "M1"
    assert body["wave"] == "WAVE_PREMIA"
    assert body["promoted"] is False
    assert body["withheld"]


def test_the_record_labels_every_bucket(record):
    labels = record["labels"]
    for bucket in ("FETCHED", "INFERRED", "NOT_MEASURED", "UNVERIFIED"):
        assert bucket in labels, bucket
        assert isinstance(labels[bucket], list) and labels[bucket], bucket


def test_no_row_is_presented_as_a_performance_claim(record):
    """The iron rule, checked mechanically on the serialised record rather than trusted.

    Scans every string in the record for the words the wave forbids. A promise of a positive
    result is the defect this programme exists to prevent, and prose is where it would hide.
    """
    banned = ("ultimate", "guarantee", "ensures", "absolute alpha")
    hits = []

    def walk(node, path):
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, path + "." + str(k))
        elif isinstance(node, (list, tuple)):
            for i, v in enumerate(node):
                walk(v, path + "[%d]" % i)
        elif isinstance(node, str):
            low = node.lower()
            for word in banned:
                if word in low:
                    hits.append((path, word))

    walk(record, "M1")
    assert hits == [], hits


def test_the_verdict_answers_the_question_it_was_asked(record):
    """M1's question is 'signal or breadth'. The verdict must answer it in words, name what it is
    NOT evidence about, and refuse to convert an uninformative reading into a refutation."""
    v = record["verdict"]
    assert v["can_48_survivors_test_the_anomaly"].startswith("NO")
    assert v["signal_or_breadth"] in ("neither is established", "the signal", "the breadth")
    assert v["what_the_earlier_failure_says_about_momentum"]
    assert v["why_48_is_not_a_cross_section"]
    assert v["not_a_refutation"] is True


def test_the_record_declares_the_literature_as_a_prior_not_a_result(record):
    """Every paper named must carry year and journal, and the record must say the prior is not the
    finding. A claim about a paper that does not name it is unusable to a reader."""
    cites = record["citations"]
    assert cites
    names = " ".join(c["source"] for c in cites)
    assert "Jegadeesh" in names and "1993" in names
    assert "McLean" in names and "Pontiff" in names and "2016" in names
    for c in cites:
        assert c["role"] in ("prior", "mechanism", "prior_and_mechanism")
        assert c["what_it_does_not_license"]
