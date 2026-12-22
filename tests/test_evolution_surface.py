"""WAVE_EVOLVE2 / unit E2 — the evolution surface, carried by the verification instrument.

THE GAP THIS FILE WAS WRITTEN AGAINST (measured): the loop's failure ledger, its refusals, its
lineage and its eliminated regions exist in ``out/wave_evolve*/`` and ``out/wave_loop/`` records
that no report reads. ``grep -n "wave_evolve" tools/verification_report.py`` returned nothing. A
governance product that cannot show its own evolution is missing the thing it sells, so the
instrument must carry the loop's own state.

WHAT THESE TESTS PIN
  1. The surface READS the loop's artifacts and reports the failure ledger BY CAUSE CLASS, the
     refusals WITH THEIR REASONS, the lineage EDGES, and the eliminated regions and cells.
  2. It shows the CURRENT ``n_trials`` and the deflated-Sharpe bar that N implies, so a reader can
     see the bar RISE as the family grows — recomputed live with the repo's own deflator and
     cross-checked against the bar L2 recorded.
  3. ``None`` = NOT MEASURED, never 0. An EMPTY lineage is reported as EMPTY, not omitted. A
     MISSING year is MISSING. A missing artifact is NOT MEASURED, never a zero.
  4. The hash chain is REUSED from ``tools/enforcement_record.py`` — no second audit mechanism.
  5. It is wired into ``tools/verification_report.py`` as a CLI flag in the same pattern as
     ``--long-horizon`` / ``--dcc``, and it makes NO performance claim: the 14 bots stay WITHHELD.

Run: env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_evolution_surface.py -ra
"""
from __future__ import annotations

import json
import os

import pytest

from harness import claim_audit as ca
from tools import evolution_surface as es
from tools import verification_report as vr

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

LEDGER = os.path.join(ROOT, "out", "wave_evolve", "M1.json")
DETECTOR = os.path.join(ROOT, "out", "wave_evolve", "M2.json")
EVOLUTION_REPORT = os.path.join(ROOT, "out", "wave_evolve", "M3.json")
REGISTRY = os.path.join(ROOT, "out", "wave_loop", "L1.json")
DEFLATOR = os.path.join(ROOT, "out", "wave_loop", "L2.json")
SCHEDULE = os.path.join(ROOT, "out", "wave_loop", "L3.json")
DOC = os.path.join(ROOT, "docs", "EVOLUTION_SURFACE.md")

GOLD_MISSING = [1999, 2000, 2001, 2002, 2003]

#: The six recorded cause classes, in the ledger's own order.
CAUSE_CLASSES = (
    "information ratio insufficient",
    "cost exceeds edge",
    "turnover excessive",
    "not measured",
    "sample insufficient",
    "no trade",
)


def _state(root=None):
    return es.build_evolution_state(root=root)


# ---------------------------------------------------------------- 0. the sources exist


def test_the_artifacts_the_surface_reads_all_exist():
    for path in (LEDGER, DETECTOR, EVOLUTION_REPORT, REGISTRY, DEFLATOR, SCHEDULE):
        assert os.path.isfile(path), "the surface reads this artifact and it is missing: %s" % path
    assert os.path.isfile(DOC), "docs/EVOLUTION_SURFACE.md is a deliverable of this unit"


def test_the_surface_declares_the_artifact_paths_it_reads():
    assert set(es.ARTIFACT_PATHS) >= {
        "failure_ledger", "repeat_detector", "evolution_report",
        "registry", "deflator", "schedule",
    }
    assert es.ARTIFACT_PATHS["failure_ledger"].replace(os.sep, "/") == "out/wave_evolve/M1.json"


def test_the_hash_chain_is_reused_never_rebuilt():
    """The chain, the canonical serialisation and the seal come from the enforcement record."""
    assert es.HASH_CHAIN_REUSED_FROM.replace(os.sep, "/") == "tools/enforcement_record.py"
    assert es.SECOND_AUDIT_MECHANISM_BUILT is False
    assert callable(es.seal_commitment) and callable(es._sha256_hex) and callable(es._canon)
    # the reused primitives are the enforcement record's own objects, not re-implementations
    from tools import enforcement_record as er
    assert es._canon is er._canon
    assert es._sha256_hex is er._sha256_hex
    assert es.seal_commitment is er.seal_commitment
    assert es.AuditChain is er.AuditChain


# ---------------------------------------------------------------- 1. load_artifacts


def test_load_artifacts_reads_every_record_with_a_canonical_digest():
    loaded = es.load_artifacts()
    assert loaded["root"] == ROOT
    assert loaded["present_count"] == 6
    assert loaded["missing"] == []
    for name, entry in loaded["artifacts"].items():
        assert entry["present"] is True, name
        assert isinstance(entry["record"], dict) and entry["record"], name
        assert isinstance(entry["digest"], str) and len(entry["digest"]) == 64, name
    # the digest is the repo's one canonical digest (enforcement_record._canon/_sha256_hex)
    m1 = loaded["artifacts"]["failure_ledger"]
    assert m1["digest"] == es._sha256_hex(es._canon(m1["record"]))


def test_a_missing_artifact_is_reported_missing_never_as_a_zero(tmp_path):
    """A root with no artifacts yields MISSING entries and NO section invented from nothing."""
    loaded = es.load_artifacts(str(tmp_path))
    assert loaded["present_count"] == 0
    assert sorted(loaded["missing"]) == sorted(es.ARTIFACT_PATHS)
    for entry in loaded["artifacts"].values():
        assert entry["present"] is False
        assert entry["record"] is None
        assert entry["digest"] is None


# ---------------------------------------------------------------- 2. the failure ledger


def test_the_failure_ledger_is_reported_by_cause_class():
    led = es.failure_ledger_by_cause_class(es.load_artifacts())
    assert led["measured"] is True
    assert led["failure_count"] == 7
    assert led["class_count"] == 6
    assert list(led["by_cause_class"]) == list(CAUSE_CLASSES)
    per = led["by_cause_class"]
    assert len(per["information ratio insufficient"]["candidates"]) == 7
    assert per["information ratio insufficient"]["cells"] == 4
    assert per["cost exceeds edge"]["cells"] == 3
    assert per["turnover excessive"]["cells"] == 3
    assert per["not measured"]["cells"] == 3
    assert per["sample insufficient"]["cells"] == 1
    assert per["no trade"]["cells"] == 1


def test_every_cause_class_carries_the_gates_own_failing_check():
    """A cause class is DERIVED from a failing check, so each must name the check behind it."""
    per = es.failure_ledger_by_cause_class(es.load_artifacts())["by_cause_class"]
    for cls, block in per.items():
        assert block["failing_check"], "cause class %r names no failing check" % cls
    assert "positive_information_ratio" in per["information ratio insufficient"]["failing_check"]
    assert "trades_total" in per["no trade"]["failing_check"]


def test_the_ledger_keeps_every_candidate_and_its_region():
    led = es.failure_ledger_by_cause_class(es.load_artifacts())
    everything = set()
    for block in led["by_cause_class"].values():
        everything |= set(block["candidates"])
    assert everything == {"Apex_ExecutionAC", "Apex_FadeExtreme", "Apex_GoldTrend",
                          "Apex_QuoteLadder", "Apex_SessionBreak", "Apex_VolExpansion",
                          "yield_curve_regime"}
    assert led["regions"] == ["direction=dial;threshold_sessions=20-29;scale=0.0",
                              "instrument=EURUSD;period=H1", "instrument=GBPJPY;period=H1",
                              "instrument=XAUUSD;period=H4"]


def test_a_missing_year_is_MISSING_never_a_loss():
    led = es.failure_ledger_by_cause_class(es.load_artifacts())
    assert led["missing_years"] == {"Apex_GoldTrend": GOLD_MISSING}
    assert led["missing_marker"] == "MISSING"
    # the cause class that names it is the sample class, and it is reported
    assert "sample insufficient" in led["by_cause_class"]
    assert led["by_cause_class"]["sample insufficient"]["candidates"] == ["Apex_GoldTrend"]


def test_not_measured_is_named_as_not_measured_never_a_passing_zero():
    led = es.failure_ledger_by_cause_class(es.load_artifacts())
    nm = led["not_measured"]
    assert nm["class"] == "not measured"
    assert "Apex_QuoteLadder" in nm["candidates"]
    assert es.NOT_MEASURED == "NOT MEASURED"
    assert "EMPTY BOOK" in nm["rule"].upper() or "empty book" in nm["rule"]


def test_a_missing_ledger_artifact_yields_NOT_MEASURED_never_zero(tmp_path):
    led = es.failure_ledger_by_cause_class(es.load_artifacts(str(tmp_path)))
    assert led["measured"] is False
    assert led["failure_count"] is None          # NOT MEASURED, never 0
    assert led["by_cause_class"] == {}
    assert led["reason"], "a section that cannot be measured must state WHY"


# ---------------------------------------------------------------- 3. eliminated regions


def test_the_eliminated_regions_and_cells_are_reported():
    elim = es.eliminated(es.load_artifacts())
    assert elim["measured"] is True
    assert elim["cell_count"] == 15
    assert elim["region_count"] == 4
    assert len(elim["cells"]) == 15
    assert ("no trade", "instrument=EURUSD;period=H1") in elim["cells"]
    assert ("information ratio insufficient",
            "direction=dial;threshold_sessions=20-29;scale=0.0") in elim["cells"]


def test_every_eliminated_region_names_its_cells_and_the_candidates_in_it():
    elim = es.eliminated(es.load_artifacts())
    by_region = {r["region"]: r for r in elim["regions"]}
    assert set(by_region) == {"direction=dial;threshold_sessions=20-29;scale=0.0",
                              "instrument=EURUSD;period=H1", "instrument=GBPJPY;period=H1",
                              "instrument=XAUUSD;period=H4"}
    assert by_region["instrument=XAUUSD;period=H4"]["cells"] == 5
    assert by_region["instrument=EURUSD;period=H1"]["cells"] == 5
    assert by_region["instrument=GBPJPY;period=H1"]["cells"] == 4
    assert by_region["direction=dial;threshold_sessions=20-29;scale=0.0"]["cells"] == 1
    assert by_region["instrument=XAUUSD;period=H4"]["candidates"] == ["Apex_GoldTrend"]
    assert sum(r["cells"] for r in elim["regions"]) == 15


# ---------------------------------------------------------------- 4. refusals


def test_the_refusals_are_counted_with_their_reasons():
    ref = es.refusals(es.load_artifacts())
    assert ref["measured"] is True
    by_name = {s["name"]: s for s in ref["sources"]}
    assert by_name["repeat detector"]["count"] == 2
    assert by_name["re-entry guard"]["count"] == 3
    assert by_name["raw-return promotion guard"]["count"] == 4
    assert ref["total"] == 9
    for src in ref["sources"]:
        assert src["guard"], "a refusal must name the guard that made it"
        assert src["record"], "a refusal must name the record it is written in"
        assert len(src["reasons"]) == src["count"]
        for reason in src["reasons"]:
            assert isinstance(reason, str) and reason.strip()


def test_a_repeat_refusal_carries_the_failure_it_matched():
    ref = es.refusals(es.load_artifacts())
    repeat = [s for s in ref["sources"] if s["name"] == "repeat detector"][0]
    first = repeat["entries"][0]
    assert first["candidate_id"] == "repeat_attempt_1"
    assert first["matched_failures"] == ["yield_curve_regime"]
    assert first["cause_class"] == "information_ratio_insufficient"
    assert "REFUSED" in first["reason"]
    assert all(e["admitted"] is False for e in repeat["entries"])


def test_the_reentry_refusals_name_what_was_refused():
    ref = es.refusals(es.load_artifacts())
    reentry = [s for s in ref["sources"] if s["name"] == "re-entry guard"][0]
    cases = {e["case"] for e in reentry["entries"]}
    assert cases == {"an empty declared change", "the identical hypothesis", "an empty hypothesis"}
    assert all("SAME hypothesis" in r or "WHAT CHANGED" in r or "NEW hypothesis" in r
               for r in reentry["reasons"])


def test_a_missing_refusal_source_is_NOT_MEASURED_never_a_zero(tmp_path):
    ref = es.refusals(es.load_artifacts(str(tmp_path)))
    assert ref["measured"] is False
    assert ref["total"] is None
    assert ref["sources"] == []
    assert ref["reason"]


# ---------------------------------------------------------------- 5. lineage


def test_the_lineage_edges_are_reported_with_both_ends():
    lin = es.lineage(es.load_artifacts())
    assert lin["measured"] is True
    assert lin["detector_edge_count"] == 2
    for edge in lin["detector_edges"]:
        assert edge["from"] == "yield_curve_regime"
        assert edge["to"] in ("repeat_attempt_1", "change_with_no_citation_2")
        assert edge["outcome"] == "REFUSED"
        assert edge["cause_class"] == "information_ratio_insufficient"
        assert edge["region"] == "yield_curve_threshold_sessions_21"
        assert edge["source"] == "out/wave_evolve/M2.json :: refusal_records"


def test_the_reentry_edge_is_reported_from_the_guard_that_admitted_it():
    lin = es.lineage(es.load_artifacts())
    assert lin["reentry_edge_count"] == 1
    edge = lin["reentry_edges"][0]
    assert edge["from"] == "Apex_VolExpansion"
    assert edge["to"] == "Apex_VolExpansion__v2"
    assert edge["kind"] == "reentry" and edge["outcome"] == "ADMITTED"
    assert edge["n_trials_after"] == 8


def test_an_empty_lineage_is_reported_as_EMPTY_never_omitted():
    """No candidate has yet been admitted as a derivation: that must be visible, not absent."""
    lin = _state()["lineage"]
    assert lin["registry_citation_edges"] == []
    assert lin["admission_edges"] == []
    assert lin["registry_citation_edge_count"] == 0
    assert lin["admission_edge_count"] == 0
    assert "registry_citation_edges" in lin["empty_categories"]
    assert "admission_edges" in lin["empty_categories"]
    assert lin["complete"] is True
    assert lin["candidates_examined"] == 7


def test_a_partially_present_lineage_names_the_parts_it_could_not_measure(tmp_path):
    """Only the detector record is present: its edges are MEASURED, the rest is NOT MEASURED."""
    import shutil

    dest = tmp_path / "out" / "wave_evolve"
    dest.mkdir(parents=True)
    shutil.copyfile(DETECTOR, str(dest / "M2.json"))
    loaded = es.load_artifacts(str(tmp_path))
    assert loaded["present_count"] == 1
    lin = es.lineage(loaded, [])
    assert lin["measured"] is True
    assert lin["detector_edge_count"] == 2
    assert lin["reentry_edge_count"] is None            # NOT MEASURED, never 0
    assert "reentry_edges" in lin["not_measured_categories"]
    assert lin["complete"] is False
    assert lin["registry_citation_edge_count"] == 0     # measured: the registry was read
    assert "registry_citation_edges" in lin["empty_categories"]


def test_a_missing_lineage_artifact_is_NOT_MEASURED_never_empty_by_accident(tmp_path):
    lin = es.lineage(es.load_artifacts(str(tmp_path)))
    assert lin["measured"] is False
    assert lin["edge_count"] is None
    assert lin["reason"]


# ---------------------------------------------------------------- 6. n_trials and the bar


def test_n_trials_is_derived_from_the_registry_never_typed():
    d = es.deflation_state(es.load_artifacts())
    from mql5bots.loop.registry import default_registry
    assert d["n_trials"] == default_registry().n_trials()
    assert d["n_trials_source"] == "registry.n_trials()"
    assert d["n_trials_measured"] is True


def test_the_deflated_sharpe_bar_is_shown_with_the_n_trials_it_implies():
    d = es.deflation_state(es.load_artifacts())
    assert d["bar_measured"] is True
    assert d["threshold"] == 0.97
    assert d["bar"] is not None
    assert d["n_trials"] in [p["n_trials"] for p in d["ladder"]]


def test_the_bar_recomputed_live_equals_the_bar_L2_recorded():
    """The surface does not invent the bar: it recomputes it and must match the record."""
    d = es.deflation_state(es.load_artifacts())
    with open(DEFLATOR, encoding="utf-8") as fh:
        l2 = json.load(fh)
    bars = {p["n_trials"]: p["deflated_sharpe_bar"] for p in d["ladder"]}
    assert bars[7] == pytest.approx(l2["bar_movement"]["deflated_sharpe_bar_before"], abs=1e-12)
    assert bars[8] == pytest.approx(l2["bar_movement"]["deflated_sharpe_bar_after"], abs=1e-12)
    assert d["bar"] == pytest.approx(l2["before"]["deflated_sharpe_bar"], abs=1e-12)


def test_the_bar_RISES_as_the_family_grows():
    """The property the brief requires: adding a candidate raises the raw Sharpe needed."""
    d = es.deflation_state(es.load_artifacts())
    ladder = d["ladder"]
    assert len(ladder) >= 2
    ns = [p["n_trials"] for p in ladder]
    bars = [p["deflated_sharpe_bar"] for p in ladder]
    assert ns == sorted(ns) and len(set(ns)) == len(ns)
    assert all(b is not None for b in bars)
    assert bars == sorted(bars) and bars[-1] > bars[0], bars
    assert d["rising"] is True
    assert d["recorded_movement"]["n_trials_before"] == 7
    assert d["recorded_movement"]["n_trials_after"] == 8
    assert d["recorded_movement"]["delta_bar"] > 0.0


def test_the_surface_sees_the_bar_rise_when_the_LIVE_family_grows():
    """Register one more declared candidate on the live registry: n_trials grows, the bar rises.

    This is the property the brief requires, demonstrated through the surface rather than asserted:
    ``n_trials`` is read from the registry, so a family that grows cannot test a new candidate
    against an un-deflated bar.
    """
    from mql5bots.loop.registry import Candidate, default_registry

    reg = default_registry()
    before = es.deflation_state(es.load_artifacts(), registry=reg)
    reg.register(Candidate(id="e2_probe", hypothesis="a declared probe that only grows the family",
                           params={}, registered_at="2026-10-18T00:00:00+00:00"))
    after = es.deflation_state(es.load_artifacts(), registry=reg)
    assert after["n_trials"] == before["n_trials"] + 1
    assert after["bar"] > before["bar"]
    assert after["ladder"][-1]["n_trials"] == after["n_trials"]
    assert after["ladder"][-1]["deflated_sharpe_bar"] == pytest.approx(after["bar"], abs=1e-12)


def test_the_bar_is_NOT_MEASURED_when_its_inputs_are_absent_never_zero(tmp_path):
    """No nuisance parameters -> the bar is None (NOT MEASURED), never a fabricated 0.0."""
    d = es.deflation_state(es.load_artifacts(str(tmp_path)))
    assert d["bar"] is None
    assert d["bar_measured"] is False
    assert d["reason"]
    assert d["n_trials"] is None


def test_the_surface_never_reports_the_bar_as_zero_for_an_absent_measurement():
    d = es.deflation_state(es.load_artifacts())
    for point in d["ladder"]:
        assert point["deflated_sharpe_bar"] != 0.0 or point["deflated_sharpe_bar"] is None


# ---------------------------------------------------------------- 7. the whole state


def test_the_state_assembles_every_section_and_a_cross_check():
    st = _state()
    for key in ("product", "generated_at", "root", "sources", "failure_ledger", "eliminated",
                "refusals", "lineage", "deflation", "cross_check", "withheld",
                "evidence_boundary", "no_performance_claim", "what_this_is_not"):
        assert key in st, key
    assert st["root"] == ROOT
    assert st["cross_check"]["agrees"] is True, st["cross_check"]


def test_the_cross_check_reconciles_with_the_published_evolution_report():
    st = _state()
    checks = {c["check"]: c for c in st["cross_check"]["checks"]}
    for name in ("failure_count", "cells_eliminated", "regions_eliminated",
                 "detector_edge_count", "registry_edge_count", "repeat_detector_refusals"):
        assert name in checks, name
        assert checks[name]["ok"] is True, (name, checks[name])
        assert checks[name]["derived"] == checks[name]["published"], (name, checks[name])


def test_the_state_is_json_serialisable():
    st = _state()
    blob = json.dumps(st, sort_keys=True, default=str)
    assert "EVOLUTION" in blob.upper() or "evolution" in blob
    assert json.loads(blob)["failure_ledger"]["failure_count"] == 7


def test_the_state_declares_the_14_bots_withheld_and_no_promotion():
    st = _state()
    assert st["withheld"]["bots_withheld"] is True
    assert st["withheld"]["count_withheld"] == 14
    assert st["withheld"]["no_candidate_promoted"] is True


def test_the_state_names_its_own_honest_limit():
    st = _state()
    limit = st["what_this_is_not"].lower()
    assert "tried" in limit and "eliminated" in limit
    assert "not a result" in limit or "not a performance" in limit


def test_the_surface_makes_no_performance_claim():
    st = _state()
    problems = ca.audit_text(json.dumps(st, default=str), "evolution_state")
    assert problems == [], problems


# ---------------------------------------------------------------- 8. the render


def test_the_render_carries_every_section():
    text = es.render_evolution(_state())
    for needle in ("EVOLUTION SURFACE", "FAILURE LEDGER", "ELIMINATED", "REFUSALS", "LINEAGE",
                   "n_trials", "deflated", "0.97"):
        assert needle in text, needle
    assert "Apex_GoldTrend" in text and "1999" in text
    assert "MISSING" in text


def test_the_render_prints_an_empty_lineage_as_EMPTY():
    text = es.render_evolution(_state())
    assert "EMPTY (0)" in text
    assert "registry_citation_edges" in text or "registry citation edges" in text.lower()


def test_the_render_prints_the_bar_and_the_family_size_together():
    st = _state()
    text = es.render_evolution(st)
    assert ("n_trials=%d" % st["deflation"]["n_trials"]) in text
    assert ("%.4f" % st["deflation"]["bar"]) in text


def test_the_render_makes_no_performance_claim():
    problems = ca.audit_text(es.render_evolution(_state()), "evolution_render")
    assert problems == [], problems


def test_the_render_survives_a_missing_artifact_root(tmp_path):
    text = es.render_evolution(es.build_evolution_state(root=str(tmp_path)))
    assert "NOT MEASURED" in text or "MISSING" in text
    assert es.NOT_MEASURED in text


def test_the_render_width_is_respected():
    text = es.render_evolution(_state(), width=72)
    over = [ln for ln in text.split("\n") if len(ln) > 72]
    assert over == [], over[:3]


# ---------------------------------------------------------------- 9. the panels can carry it


def test_the_surface_offers_panel_rows_a_panel_can_render():
    rows = es.panel_rows(_state())
    labels = [r[0] for r in rows]
    assert "evolution" in " ".join(labels).lower()
    assert any("n_trials" in label for label in labels)
    assert any("bar" in label.lower() for label in labels)
    for label, value in rows:
        assert isinstance(label, str) and isinstance(value, str)
        assert value != ""


def test_a_panel_row_for_an_absent_measurement_is_NOT_MEASURED_never_a_zero(tmp_path):
    """The console's own rule, applied to this surface: absent renders NOT MEASURED, never 0.00."""
    rows = dict(es.panel_rows(es.build_evolution_state(root=str(tmp_path))))
    for label in ("evolution failures", "evolution cells eliminated",
                  "evolution regions eliminated", "evolution refusals",
                  "evolution lineage edges", "evolution n_trials",
                  "evolution deflated-Sharpe bar", "evolution bar threshold"):
        assert rows[label] == es.NOT_MEASURED, (label, rows[label])


def test_the_not_measured_literal_is_one_literal_across_the_product():
    from mql5bots.panel.render import NOT_MEASURED as PANEL_NOT_MEASURED
    assert es.NOT_MEASURED == vr.NOT_MEASURED == PANEL_NOT_MEASURED == "NOT MEASURED"


# ---------------------------------------------------------------- 10. the CLI wiring


def test_the_instrument_exposes_the_evolution_flag(capsys):
    rc = vr.main(["--evolution"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "EVOLUTION SURFACE" in out
    assert "FAILURE LEDGER" in out


def test_the_instrument_emits_the_evolution_state_as_json(capsys):
    rc = vr.main(["--evolution", "--json"])
    out = capsys.readouterr().out
    assert rc == 0
    payload = json.loads(out)
    assert payload["failure_ledger"]["failure_count"] == 7
    assert payload["deflation"]["n_trials"] is not None


def test_the_instrument_refuses_a_root_with_no_artifacts(tmp_path, capsys):
    rc = vr.main(["--evolution", str(tmp_path)])
    err = capsys.readouterr().err
    assert rc == 2
    assert "evolution" in err.lower()


def test_the_instrument_still_has_its_other_surfaces():
    """Extending the instrument must not disturb the flags already there."""
    parser_flags = ("--long-horizon", "--dcc", "--fleet", "--example", "--evolution")
    with open(os.path.join(ROOT, "tools", "verification_report.py"), encoding="utf-8") as fh:
        src = fh.read()
    for flag in parser_flags:
        assert flag in src, flag
    assert vr.REQUIRED_SECTIONS == (
        "realised_carried_split", "attribution", "cost_model", "out_of_sample_result",
        "decisive_gate",
    )


# ---------------------------------------------------------------- 11. the doc


def test_the_doc_states_what_the_surface_shows_and_its_limit():
    with open(DOC, encoding="utf-8") as fh:
        text = fh.read()
    assert "out/wave_evolve/M1.json" in text
    assert "out/wave_loop/L2.json" in text
    assert "n_trials" in text
    assert "deflated" in text.lower()
    assert "TRIED" in text and "ELIMINATED" in text
    assert "NOT MEASURED" in text


def test_the_doc_names_the_feed_correctly_and_makes_no_banned_claim():
    with open(DOC, encoding="utf-8") as fh:
        text = fh.read()
    assert "Model=1" in text, "the feed is MT5 Model=1, 1-minute OHLC"
    problems = ca.audit_file(DOC)
    assert problems == [], problems
