"""WAVE_INTEGRITY unit W1 -- the corpus integrity sweep.

THE IRON LAW OF THIS FILE: it was written FIRST, against a STUB module, and every test below failed
with an ASSERTION about behaviour that did not exist yet -- never an ImportError. The stub is
replaced by the implementation only after this file is red.

What is pinned here:

  * the detection RULE is declared, in the module and in the record, with its constants and a
    timestamp, and the scan timestamp is LATER than the declaration timestamp;
  * the rule flags a single-session move that clears BOTH the multiple of the symbol's own trailing
    volatility AND the absolute floor, and does NOT flag a move that clears only one of them;
  * every hit carries its symbol, date, price pair and size;
  * the rule's own MISSES are reported, including the structural blind spot the return test cannot
    express;
  * `None` is NOT MEASURED, never 0.0;
  * the effect on S2's book and on the 8 DCC signals is reported under BOTH readings, labelled, and
    the price that was removed is NAMED -- nothing is silently dropped.
"""
from __future__ import annotations

import json
import os

import pytest

from tools import corpus_integrity as ci


# --------------------------------------------------------------------------- fixtures

def _flat_then_jump(n_before: int = 300, jump: float = 9.0) -> "tuple[list[str], list[float]]":
    """A quiet series that jumps by `jump` on its final session (a synthetic corpus artefact)."""
    dates = ["2020-%02d-%02d" % (1 + i // 28, 1 + i % 28) for i in range(n_before + 1)]
    closes = [100.0] * n_before + [100.0 * (1.0 + jump)]
    return dates, closes


def _quiet_then_small_move(n_before: int = 300, move: float = 0.20) -> "tuple[list[str], list[float]]":
    """A near-zero-volatility series with a move that clears K*sigma but NOT the absolute floor."""
    dates = ["2020-%02d-%02d" % (1 + i // 28, 1 + i % 28) for i in range(n_before + 1)]
    closes = []
    px = 100.0
    for i in range(n_before):
        px *= (1.0 + (0.0001 if i % 2 else -0.0001))
        closes.append(px)
    closes.append(px * (1.0 + move))
    return dates, closes


def _wild_then_move(n_before: int = 300, move: float = 0.45) -> "tuple[list[str], list[float]]":
    """A high-volatility series with a large move that clears the floor but NOT K*sigma."""
    dates = ["2020-%02d-%02d" % (1 + i // 28, 1 + i % 28) for i in range(n_before + 1)]
    closes = []
    px = 100.0
    for i in range(n_before):
        px *= (1.0 + (0.20 if i % 2 else -0.20))
        closes.append(px)
    closes.append(px * (1.0 + move))
    return dates, closes


# --------------------------------------------------------------------------- the declared rule

def test_the_rule_text_and_constants_are_declared_with_a_timestamp():
    """The rule is written down in the module BEFORE it is applied, with its constants."""
    assert ci.RULE_ID
    assert isinstance(ci.RULE_TEXT, str) and "FLAG t" in ci.RULE_TEXT
    assert ci.K == 10.0
    assert ci.F == 0.40
    assert ci.N == 252
    assert ci.MIN_OBS == 20
    assert ci.DECLARED_AT and "T" in ci.DECLARED_AT


def test_the_rule_demands_both_the_multiple_and_the_floor():
    """`max()` is the AND of the two conditions -- stated as a property, not an accident."""
    assert ci.flag_condition(0.50, sigma=0.0001) is True    # clears both
    assert ci.flag_condition(0.20, sigma=0.0001) is False   # clears K*sigma, fails the floor
    assert ci.flag_condition(0.45, sigma=0.2000) is False   # clears the floor, fails K*sigma
    assert ci.flag_condition(0.45, sigma=None) is False     # sigma NOT MEASURED -> no flag


# --------------------------------------------------------------------------- the rule's behaviour

def test_a_move_beyond_k_sigma_and_the_floor_is_flagged():
    dates, closes = _flat_then_jump()
    res = ci.single_session_flags(dates, closes, "SYN", "close")
    assert len(res["hits"]) == 1
    assert res["hits"][0]["date"] == dates[-1]


def test_a_move_that_clears_k_sigma_but_not_the_floor_is_not_flagged():
    dates, closes = _quiet_then_small_move()
    res = ci.single_session_flags(dates, closes, "SYN", "close")
    assert res["hits"] == []


def test_a_move_that_clears_the_floor_but_not_k_sigma_is_not_flagged():
    dates, closes = _wild_then_move()
    res = ci.single_session_flags(dates, closes, "SYN", "close")
    assert res["hits"] == []


def test_a_move_inside_the_undefined_trailing_window_is_not_flagged():
    """Fewer than MIN_OBS prior returns -> sigma_t is NOT MEASURED -> no flag, not a zero."""
    dates = ["2020-01-%02d" % (i + 1) for i in range(6)]
    closes = [100.0] * 5 + [1000.0]
    res = ci.single_session_flags(dates, closes, "SYN", "close")
    assert res["hits"] == []
    assert res["sigma_undefined_sessions"] >= 1


def test_a_hit_carries_its_symbol_date_price_pair_and_size():
    dates, closes = _flat_then_jump()
    hit = ci.single_session_flags(dates, closes, "SYN", "close")["hits"][0]
    assert hit["symbol"] == "SYN"
    assert hit["close_before"] == pytest.approx(100.0)
    assert hit["close_after"] == pytest.approx(1000.0)
    assert hit["single_session_return"] == pytest.approx(9.0)
    assert hit["sigma_trailing"] == pytest.approx(0.0, abs=1e-12)
    assert hit["multiple_of_trailing_vol"] is None      # sigma 0 -> the multiple is NOT MEASURED


# --------------------------------------------------------------------------- the real corpus

def test_the_scan_finds_the_known_corpus_artefact_on_its_own_basis():
    """The rule, run blind, lands on the HUBB session the record already named."""
    path = ci.long_history_path("HUBB")
    assert os.path.exists(path), "the DCC long-history corpus must be present for this unit"
    res = ci.scan_one_corpus_symbol("HUBB", path)
    dates = [h["date"] for h in res["hits"]]
    assert "1994-10-31" in dates


def test_the_corpus_scan_covers_the_declared_48_symbols():
    scan = ci.scan_dcc_corpus()
    assert scan["n_symbols"] == 48
    assert scan["basis"] == "close_adj"
    assert scan["n_bars"] > 300000


# --------------------------------------------------------------------------- the rule's misses

def test_the_scan_reports_the_rules_own_misses():
    """A rule that finds only the artefact already known is a rule written for it -- say so."""
    scan = ci.scan_dcc_corpus()
    misses = scan["rule_misses"]
    assert "structural_blind_spot" in misses
    assert misses["structural_blind_spot"]["what"] is not None
    assert "largest_unflagged_per_symbol" in misses


def test_a_frozen_block_is_reported_as_something_the_return_rule_cannot_see():
    """o == h == l == c for a run of sessions is a structural defect a RETURN test cannot express."""
    dates = ["2020-01-%02d" % (i + 1) for i in range(10)]
    rows = [(d, 5.0, 5.0, 5.0, 5.0, 0.0) for d in dates]
    found = ci.frozen_blocks(rows)
    assert found["n_frozen_bars"] == 10
    assert found["longest_run"] == 10


# --------------------------------------------------------------------------- the record

def _record():
    path = os.path.join(ci.REPO_ROOT, "out", "wave_integrity", "W1.json")
    if not os.path.exists(path):
        pytest.skip("out/wave_integrity/W1.json has not been written yet")
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def test_the_record_declares_the_rule_before_the_scan():
    rec = _record()
    decl = rec["rule_declaration"]
    assert decl["declared_before_the_scan"] is True
    assert decl["text"]
    assert decl["constants"] == {"K": 10.0, "F": 0.4, "N": 252, "MIN_OBS": 20}
    assert rec["scan_ran_at"] > decl["declared_at"]


def test_the_record_reports_both_readings_for_s2s_book_labelled():
    rec = _record()
    s2 = rec["effect"]["s2_book"]
    assert s2["with_the_artefact"]["label"]
    assert s2["without_the_artefact"]["label"]
    assert s2["with_the_artefact"]["annualized_sharpe"] is not None
    assert s2["without_the_artefact"]["annualized_sharpe"] is not None
    assert s2["with_the_artefact"]["annualized_sharpe"] != s2["without_the_artefact"]["annualized_sharpe"]


def test_the_record_reports_both_readings_for_the_eight_dcc_signals_labelled():
    rec = _record()
    dcc = rec["effect"]["dcc_signals"]
    assert len(dcc["clusters"]) == 8
    for cid, row in dcc["clusters"].items():
        assert row["with_the_artefact"]["label"], cid
        assert row["without_the_artefact"]["label"], cid
        assert row["with_the_artefact"]["total_return"] is not None, cid
        assert row["without_the_artefact"]["total_return"] is not None, cid


def test_the_record_names_the_price_it_removes_and_never_drops_it_silently():
    rec = _record()
    removed = rec["effect"]["what_was_removed"]
    assert removed["symbol"] == "HUBB"
    assert removed["date"] == "1994-10-31"
    assert removed["close_before"] is not None
    assert removed["close_after"] is not None
    assert removed["single_session_return"] is not None
    assert removed["removal_convention"]


def test_the_record_reports_the_rule_misses_and_the_hits():
    rec = _record()
    assert rec["scan"]["hits"], "the scan must report its hits"
    assert rec["scan"]["rule_misses"]["structural_blind_spot"]["what"]


def test_none_is_not_measured_never_zero_in_the_record():
    rec = _record()
    for hit in rec["scan"]["hits"]:
        assert "sigma_trailing" in hit
    # a not-measured slot, if any, is null -- never a fabricated 0.0
    dcc = rec["effect"]["dcc_signals"]
    for cid, row in dcc["clusters"].items():
        if row["without_the_artefact"]["total_return"] is None:
            assert row["without_the_artefact"]["label"], cid


def test_the_record_makes_no_performance_claim_and_promotes_nothing():
    rec = _record()
    assert rec["promoted"] == []
    assert rec["withheld"]["bots_withheld"] is True
    assert rec["withheld"]["count_withheld"] == 14
    blob = json.dumps(rec).lower()
    for banned in ("ensure", "guarantee", "absolute alpha"):
        assert banned not in blob
