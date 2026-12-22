"""Tests for WAVE_CONTROL unit C1 -- the artefact-free book on the SPLICE-REPAIRED corpus.

WRITTEN FIRST. Every assertion below is about a CONVENTION or a FETCHED reading, never about a
number this module happened to produce: a test pinned to today's value goes red at the next
correction, so the conventions are what is pinned.

The corpus is not written to anywhere. ``out/`` records are READ (W1's, S2's) and never written;
the record this module owns is written to a temp path in the test, and to its mandatory path only
by the module's own CLI.
"""
from __future__ import annotations

import json
import math
import os

import pytest

from mql5bots.shape import cross_sectional as xs
from mql5bots.shape import spliced_book as sb
from tools import corpus_integrity as ci
from tools.eval_runner import GATE_CONDITIONS

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W1 = os.path.join(REPO, "out", "wave_integrity", "W1.json")
S2_SUPERSEDED = os.path.join(REPO, "out", "wave_shape", "S2_SUPERSEDED.json")

#: W1's recorded reading of S2's book with the pre-splice prefix rescaled. FETCHED from
#: ``out/wave_integrity/W1.json :: effect.s2_book.splice_repair``.
W1_SPLICE_SHARPE = 0.12963059890332906
W1_SPLICE_NET = 0.37490203622891993
W1_SPLICE_KURTOSIS = 7.357648027361522
W1_SPLICE_FACTOR = 9.859314617037096


@pytest.fixture(scope="module")
def record():
    return sb.run_c1()


# --------------------------------------------------------------------- the repair is W1's, not a new one


def test_the_repair_rule_is_w1s_own_and_not_a_second_one():
    """The rule is REUSED BY IMPORT, so a second implementation cannot drift from the first."""
    assert sb._rescale_prefix is ci._rescale_prefix
    assert sb._splice_factor is ci._splice_factor
    assert ci.RULE_ID == "corpus_integrity_detection_rule_v1"
    assert lru_constants_agree()


def lru_constants_agree() -> bool:
    """W1's declared constants are the ones the record states -- read, not restated."""
    with open(W1, "r", encoding="utf-8") as handle:
        body = json.load(handle)
    declared = body["rule_declaration"]["constants"]
    return (float(declared["K"]) == float(ci.K) and float(declared["F"]) == float(ci.F)
            and int(declared["N"]) == int(ci.N) and int(declared["MIN_OBS"]) == int(ci.MIN_OBS))


def test_the_convention_is_splice_repair_and_row_deletion_is_not_used():
    """W1 measured that row deletion RELOCATES the artefact for an index-based engine."""
    assert sb.convention() == "splice_repaired_prefix_rescaled"


def test_the_declared_structural_criterion_selects_exactly_one_of_w1s_flags():
    """W1's rule flags a MOVE; it does not decide defect vs event. The structural signature does.

    The criterion is declared in the module BEFORE the selection runs: a flagged session preceded
    by at least ``SPLICE_FROZEN_RUN_MIN`` frozen sessions is a SPLICE. Exactly one of the nine
    qualifies, and it is the one W1 named.
    """
    hits = sb.flagged_sessions(sb.read_corpus_record(W1))
    assert len(hits) == 9, "W1's record carries nine flags on the 48-symbol panel"
    selected = sb.select_splices(hits)
    assert len(selected) == 1
    assert selected[0]["symbol"] == "HUBB"
    assert selected[0]["date"] == "1994-10-31"
    assert int(sb.SPLICE_FROZEN_RUN_MIN) >= 20
    # the eight the criterion does NOT select are real events on W1's own structural reading
    untouched = [h for h in hits if h not in selected]
    assert len(untouched) == 8


def test_the_splice_zeroes_one_session_and_drops_no_session():
    """The repair's whole claim: no row removed, one session's return becomes zero."""
    prices = xs.load_universe()
    report = sb.splice_repair(prices, sb.select_splices(
        sb.flagged_sessions(sb.read_corpus_record(W1))))
    repaired = report["prices"]
    assert set(repaired) == set(prices)
    symbol, date = report["applied"][0]["symbol"], report["applied"][0]["date"]
    assert set(repaired[symbol]) == set(prices[symbol]), "a splice repair removes NO session"
    dates = sorted(repaired[symbol])
    i = dates.index(date)
    session_return = repaired[symbol][date] / repaired[symbol][dates[i - 1]] - 1.0
    assert abs(session_return) < 1e-12, "the splice session's return is zero after the repair"
    # every OTHER symbol is untouched, bit for bit
    for other in prices:
        if other != symbol:
            assert repaired[other] == prices[other]
    # the prefix IS rescaled, and by the measured factor
    factor = report["applied"][0]["factor"]
    assert factor > 1.0
    assert abs(repaired[symbol][dates[0]] - prices[symbol][dates[0]] * factor) < 1e-12


def test_the_factor_is_measured_from_the_corpus_and_agrees_with_w1s_record():
    """FETCHED reproduction: the corpus produces W1's factor; the factor is not typed in."""
    report = sb.splice_repair(xs.load_universe(), sb.select_splices(
        sb.flagged_sessions(sb.read_corpus_record(W1))))
    applied = report["applied"][0]
    assert abs(applied["factor"] - W1_SPLICE_FACTOR) < 1e-12
    assert abs(applied["factor"] - applied["recorded_factor"]) < 1e-12, (
        "the factor computed from the corpus IS the factor W1 recorded")


# --------------------------------------------------------------------- the book reproduces W1


def test_the_repaired_book_reproduces_w1s_recorded_reading():
    """FETCHED cross-check: the same corpus, the same repair, S2's own engine, W1's number."""
    repaired = sb.load_repaired_corpus()
    assert abs(repaired["book"]["annualized_sharpe"] - W1_SPLICE_SHARPE) < 1e-12
    assert abs(repaired["book"]["net_total_return"] - W1_SPLICE_NET) < 1e-12
    assert abs(repaired["book"]["raw_kurtosis"] - W1_SPLICE_KURTOSIS) < 1e-12


def test_the_artefact_free_moments_are_NEAR_NORMAL_and_that_is_the_regime_change():
    """The bar's driver moved: 605.7 raw kurtosis with the artefact, ~7.4 without.

    Pinned as a RELATIONSHIP against the recorded with-artefact kurtosis rather than as today's
    number, so the test survives a future correction of either reading.
    """
    with open(W1, "r", encoding="utf-8") as handle:
        body = json.load(handle)
    recorded_with = body["effect"]["s2_book"]["with_the_artefact"]["raw_kurtosis"]
    measured_without = sb.load_repaired_corpus()["book"]["raw_kurtosis"]
    assert recorded_with > 100.0
    assert measured_without < 12.0
    assert measured_without < recorded_with / 50.0


def test_the_book_is_one_candidate_with_no_variants():
    """ONE candidate. A family of variants is a search; this is not one."""
    reg = sb.registry_for_candidate()
    family = [c for c in reg.all() if c.params.get("family") == sb.FAMILY]
    assert len(family) == 1
    assert family[0].id == sb.CANDIDATE_ID
    assert family[0].hypothesis.strip()
    assert sb.n_variants() == 1


def test_n_trials_is_derived_from_the_registry_and_includes_the_inherited_family():
    """n_trials is a property of the registry, never a typed number."""
    reg = sb.registry_for_candidate()
    inherited = sb.inherited_n_trials()
    assert reg.n_trials() == inherited + 1, "this candidate adds exactly one trial"
    assert int(sb.n_trials()) == int(reg.n_trials())
    with pytest.raises(ValueError):
        sb.bar_for(n_trials=float(reg.n_trials()) + 7.0,
                   trial_sharpe_variance=0.0038, sample_length=9569.0,
                   skew=0.0, kurtosis=3.0, registry=reg)


# --------------------------------------------------------------------- the bar arithmetic, stated first


def test_the_bar_rises_with_n_trials_at_a_fixed_variance():
    """The deflation is the only thing varying, so this is the breadth term and nothing else."""
    var = sb.load_repaired_corpus()["trials"]["trial_sharpe_variance"]
    bars = [sb.bar_for(n, var, 9569.0, 0.0, 3.0) for n in (3, 7, 13, 25, 26)]
    assert all(b is not None for b in bars)
    assert bars == sorted(bars), "a wider search cannot LOWER the bar at fixed moments"


def test_the_briefs_ladder_reproduces_only_at_the_recorded_defective_variance():
    """The brief's ladder (0.1069 / 0.1619 / 0.1945 / 0.2247) is stated as the artefact-free bar.

    It REPRODUCES -- at the trial-Sharpe variance W2 recorded as DEFECTIVE (0.010562869681059992),
    which the turnover-read defect had inflated by 2.78x. At the variance the repaired corpus
    actually measures, the same ladder is materially lower. Both readings are reported; neither is
    substituted for the other. This pins the CORRECTION, not a replacement number.
    """
    with open(os.path.join(REPO, "out", "wave_integrity", "W2.json"), "r", encoding="utf-8") as fh:
        w2 = json.load(fh)
    defective_var = w2["both_readings"]["recorded_defective"]["trial_sharpe_variance"]
    brief = sb.bar_ladder(defective_var, 9569.0, (3, 7, 13, 25), {"skew": 0.0, "kurtosis": 3.0})
    assert abs(brief["bars"]["25"] - 0.2247) < 5e-4, "the brief's ladder is at the DEFECTIVE variance"
    assert abs(brief["bars"]["3"] - 0.1069) < 5e-4
    measured_var = sb.load_repaired_corpus()["trials"]["trial_sharpe_variance"]
    own = sb.bar_ladder(measured_var, 9569.0, (3, 7, 13, 25), {"skew": 0.0, "kurtosis": 3.0})
    assert own["bars"]["25"] < brief["bars"]["25"], (
        "at the book's own measured variance the bar is LOWER than the brief's ladder")
    assert measured_var < defective_var


def test_the_disposition_does_not_depend_on_which_bar_is_used(record):
    """A correction that changed the VERDICT would need the verdict re-derived, not asserted."""
    rec = record
    sharpe = rec["evaluation"]["annualized_sharpe"]
    assert sharpe < rec["bar"]["at_own_n_trials_own_moments"]
    assert sharpe < rec["bar"]["brief_arithmetic_at_the_defective_variance"]
    assert rec["disposition"]["gate_passed"] is False


# --------------------------------------------------------------------- the gate, unchanged


def test_the_gate_is_the_loops_own_and_reports_its_own_four_conditions(record):
    assert sb.gate_for_evidence is not None
    rec = record
    assert tuple(rec["gate"]["checks"]) == tuple(GATE_CONDITIONS)
    assert rec["gate"]["gate_passed"] == all(rec["gate"]["checks"].values())
    # the unchanged gate is the loop's own, by identity of module and function name
    from mql5bots.loop import derivations as dv
    assert sb.gate_for_evidence.__module__ == dv.gate_for.__module__


def test_both_benchmarks_are_reported_and_the_primary_matches_the_exposure(record):
    rec = record
    book = rec["evaluation"]
    assert rec["benchmarks"]["primary"] == "cash"
    assert rec["benchmarks"]["secondary"] == "equal_weight_buyhold_of_the_same_universe"
    assert book["information_ratio_cash"] is not None
    assert book["information_ratio_buyhold"] is not None
    # this book is dollar-neutral, so cash is the exposure-matched control -- declared, not chosen
    assert book["weight_sum_max_abs"] < 1e-12, "the weights sum to zero every session"
    # the gate's ratio slot carries the PRIMARY benchmark's ratio
    assert abs(rec["gate"]["information_ratio"] - book["information_ratio_cash"]) < 1e-15
    # the same gate under the harder benchmark is reported beside it, never instead of it
    assert rec["gate_secondary_benchmark"]["information_ratio"] == book["information_ratio_buyhold"]


def test_a_failed_candidate_is_retired_with_its_reason_and_its_region_eliminated(record):
    rec = record
    disp = rec["disposition"]
    if disp["gate_passed"]:
        pytest.skip("this candidate did not fail, so there is no retirement to check")
    assert disp["failed_conditions"] == ["deflated_sharpe_ge_0.97"]
    assert disp["retired"] is True
    assert disp["reason"].strip()
    assert rec["eliminated_regions"] == [sb.REGION_NAME]
    assert rec["promoted"] == []


# --------------------------------------------------------------------- the held-out split


def test_the_held_out_split_is_declared_before_the_run_and_the_halves_are_disjoint(record):
    halves = record["held_out"]
    assert halves["rule_id"] == sb.HELD_OUT_RULE_ID
    assert halves["declared_at"] <= record["evaluated_at"], "the split rule precedes the evaluation"
    dev, test = halves["dev"], halves["test"]
    assert dev["n_sessions"] + test["n_sessions"] == record["evaluation"]["n_observations"]
    assert dev["last_date"] < test["first_date"], "the halves do not touch"
    assert dev["first_date"] < dev["last_date"] < test["first_date"] < test["last_date"]


def test_both_halves_are_reported_separately_and_never_averaged(record):
    halves = record["held_out"]
    for side in ("dev", "test"):
        block = halves[side]
        for key in ("annualized_return", "annualized_sharpe", "information_ratio_cash",
                    "information_ratio_buyhold", "net_total_return", "max_drawdown"):
            assert key in block
        assert block["n_sessions"] > 1
    # there is no FIELD anywhere that carries a mean of the two halves -- checked on the keys, not
    # on the prose (the note states the rule, so a substring search would flag its own explanation)
    assert halves["never_averaged"] is True
    forbidden = {"average", "mean", "combined", "pooled", "both_halves", "aggregate"}
    keys = set()

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                keys.add(str(key).lower())
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(halves)
    assert not (keys & forbidden), "no field may carry a mean of the two halves"


def test_a_half_that_cannot_be_measured_is_None_not_zero():
    halves = sb.held_out_halves([], [])
    assert halves["dev"]["annualized_sharpe"] is None
    assert halves["test"]["annualized_sharpe"] is None
    assert halves["dev"]["n_sessions"] == 0


def test_the_held_out_second_half_is_the_same_measurement_with_or_without_the_repair(record):
    """The repair rescales a PREFIX, so it cannot reach the second half.

    MEASURED identity against a FETCHED record value: the TEST half reported here is numerically the
    same reading W2 recorded on the corpus as it is. So the held-out failure is not an artefact of
    the repair -- and the DEV half, which the repair CAN reach, moved DOWN.
    """
    block = record["held_out"]["the_second_half_carries_no_repair_effect"]
    assert block["identical_to_the_artefact_in_reading"] is True
    assert block["difference"] < 1e-15
    moved = block["the_dev_half_did_move_and_it_moved_DOWN"]
    assert moved["movement"] < 0.0, "the repair cost the first half return, it did not add any"


# --------------------------------------------------------------------- the statistics, wired not rebuilt


def test_pbo_is_not_measured_for_a_single_candidate_and_says_so(record):
    """A single trial has no selection to overfit; a fabricated 0.0 would be a false clearance."""
    assert sb.pbo_for_one_candidate() is None
    assert record["pbo"]["single_candidate"] is None
    assert "not measured" in record["pbo"]["single_candidate_reason"].lower()
    family_pbo = record["pbo"]["family_matrix_declared_alignment"]
    assert 0.0 <= family_pbo <= 1.0
    assert record["pbo"]["family_matrix_first_rows_truncation"] is not None


def test_the_statistics_are_signalterms_implementations_not_rebuilds():
    """Wired, not rebuilt: every statistic is the SAME OBJECT the adapters already publish.

    The chain is ``signalterm`` -> S2's adapter (``cross_sectional``) / the loop's deflator -> this
    module. Asserted by identity, so a second implementation appearing here would be a different
    object and this test would say so.
    """
    from mql5bots.loop import deflator as df
    assert sb.xs._information_ratio is xs._information_ratio
    assert sb.xs.deflation_bar_for is xs.deflation_bar_for
    assert sb.xs.pbo is xs.pbo
    assert sb.df.deflated_sharpe_probability is df.deflated_sharpe_probability
    assert sb.gate_for_evidence is sb.dv.gate_for
    # and the statistic actually comes out of the wired function, not a local formula
    one = [0.01, -0.02, 0.015, 0.0, 0.005]
    assert sb.pbo_for_one_candidate(one) == xs.pbo({"the_one_candidate": one})


def test_the_cost_sweep_reports_the_whole_curve_not_one_level(record):
    sweep = record["cost_sweep"]
    assert sorted(float(k) for k in sweep["levels"]) == [0.0, 5.0, 22.185]
    for level in sweep["levels"]:
        block = sweep[level]
        assert block["net_total_return"] is not None
        assert block["annualized_sharpe"] is not None
        assert block["turnover_total"] > 0.0
    # the gross series is what the cost is charged against, so cost can only reduce the net
    assert sweep["0.0"]["net_total_return"] >= sweep["22.185"]["net_total_return"]


def test_the_record_carries_the_mandatory_path_and_never_writes_a_foreign_one():
    assert sb.RECORD_PATH.replace(os.sep, "/") == "out/wave_control/C1.json"


def test_the_record_writes_to_a_temp_path_and_leaves_the_records_alone(record, tmp_path):
    target = tmp_path / "C1.json"
    path = sb.write_record(record, path=str(target))
    body = json.loads(target.read_text(encoding="utf-8"))
    assert path == str(target)
    for key in ("pre_registration", "benchmarks", "held_out", "bar", "disposition",
                "evaluation", "cost_sweep", "pbo", "gate", "labels"):
        assert key in body


def test_no_promise_words_anywhere(record):
    """The brief's banned vocabulary, checked mechanically on the module and the record."""
    banned = ("ensure", "guarantee", "absolute alpha")
    with open(os.path.join(REPO, "src", "mql5bots", "shape", "spliced_book.py"),
              encoding="utf-8") as handle:
        src = handle.read().lower()
    for word in banned:
        assert word not in src
    flat = json.dumps(record).lower()
    for word in banned:
        assert word not in flat


def test_the_gate_summary_is_PARSED_not_restated():
    """The canonical gate's counts come from its own output, and a missing count is None, not 0."""
    log = ("platform darwin -- Python 3.9.6, pytest-8.4.2\n"
           "collected 3126 items\n\n"
           "========== 1 failed, 3113 passed, 11 skipped, 1 xfailed in 361.88s (0:06:01) ==========\n")
    parsed = sb.parse_gate_log(log)
    assert parsed["failed"] == 1 and parsed["passed"] == 3113
    assert parsed["skipped"] == 11 and parsed["xfailed"] == 1
    assert parsed["zero_failed"] is False
    assert parsed["summary_line"].startswith("1 failed")
    green = sb.parse_gate_log("====== 3125 passed, 11 skipped, 1 xfailed in 361.88s ======\n")
    assert green["failed"] == 0 and green["zero_failed"] is True
    nothing = sb.parse_gate_log("")
    assert nothing["summary_line"] is None
    assert nothing["zero_failed"] is None, "no summary is NOT MEASURED, never a clean bar"
    assert nothing["passed"] is None


def test_every_claim_is_labelled(record):
    labels = record["labels"]
    assert set(labels) >= {"FETCHED", "INFERRED", "NOT_MEASURED", "UNVERIFIED"}
    assert record["withheld"]["bots_withheld"] is True
    assert record["withheld"]["count_withheld"] == 14
    assert record["promoted"] == []
