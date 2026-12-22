"""
WAVE_VERIFY30 / unit Z1 — the verification instrument against the 30-YEAR evidence.

THE GAP THIS FILE WAS WRITTEN AGAINST (measured: ``grep -n wave_30y tools/verification_report.py``
returned nothing). The instrument could read archived MT5 ``.htm`` reports via its ``reports_glob``
mechanism, but NOTHING pointed it at ``out/wave_30y/`` — so the product certified a book it could
not see.

WHAT THESE TESTS PIN
  1. The instrument can CONSUME the 30-year book: the per-bot record ``out/wave_30y/Y1.json`` and
     the archived per-year ``.htm`` corpus under ``out/wave_30y/reports/``.
  2. ``None`` = NOT MEASURED, never ``0``. ``Apex_QuoteLadder`` opened 0 trades in all 28 measured
     years; its tester net ``0.00`` is an EMPTY BOOK, not a P&L. A reader that coerces that to
     ``0.0`` is a DEFECT and the tests below catch it (including when a producer writes ``0.0``
     into the record's own summary).
  3. A MISSING year is MISSING, never a loss. ``Apex_GoldTrend`` carries
     ``missing_years = [1999, 2000, 2001, 2002, 2003]`` (XAUUSD history begins 2004), so its
     summary is over 23 measured years — a summary that divides by 28 is WRONG.
  4. The DCC record (``out/wave_30y/Y2.json``, repo ``dcc-phase-signals``) carries
     ``labelling.variant = "PRICE-ONLY"``. Anything reporting that run MUST carry the label;
     presenting it as filing-driven is a fabrication.

Run: /usr/bin/python3 -m pytest tests/test_verification_30y.py -ra
"""
from __future__ import annotations

import glob
import json
import os
import shutil

import pytest

from harness import claim_audit as ca

from tools.verification_report import (NOT_MEASURED, WAVE_30Y_RECORD, WAVE_30Y_REPORTS_GLOB,
                                       dcc_long_horizon, load_book, load_long_horizon,
                                       long_horizon_summary, main, realised_carried_split,
                                       reconcile_long_horizon, render_dcc_run,
                                       render_long_horizon)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
Y1_RECORD = os.path.join(ROOT, "out", "wave_30y", "Y1.json")
Y1_REPORTS = os.path.join(ROOT, "out", "wave_30y", "reports")

MEASURED_BOTS = ("Apex_ExecutionAC", "Apex_FadeExtreme", "Apex_GoldTrend", "Apex_QuoteLadder",
                 "Apex_SessionBreak", "Apex_VolExpansion")

GOLD_MISSING = [1999, 2000, 2001, 2002, 2003]


# ------------------------------------------------------------------ the DCC record

def _dcc_record_path():
    """The DCC long-horizon record. Lives in the sibling repo; env override for other hosts."""
    env = os.environ.get("DCC_WAVE_30Y_Y2")
    cands = ([env] if env else []) + [
        os.path.expanduser("~/knowledge/dcc-phase-signals/out/wave_30y/Y2.json"),
        os.path.join(ROOT, "out", "wave_30y", "Y2.json")]
    for c in cands:
        if c and os.path.exists(c):
            return c
    return None


def _price_only_dcc_record():
    """A minimal DCC long-horizon record in the real record's shape, CARRYING its label."""
    return {
        "unit": "Y2", "wave": "WAVE_30Y", "repo": "dcc-phase-signals",
        "labelling": {
            "variant": "PRICE-ONLY",
            "statement": ("Every number in this file is the PRICE-ONLY variant of the 8 DCC phase "
                          "signals. It is NOT the filing-driven signal and must never be presented "
                          "as one."),
            "filing_driven_variant": "NOT MEASURED -- does not exist in the codebase; not zero",
        },
        "windows": {"common": {"start": "1996-02-02", "end": "2026-10-12", "years": 30.69}},
        "cost_convention": {"published_flat_bps": 5.0, "measured_mean_bps": 22.185},
        "common_window_table": {
            "C3_supply_procurement": {
                "ir": {"cost_0.0_bps": {"information_ratio": -0.436072},
                       "cost_22.185_bps": {"information_ratio": -0.544158}}},
            "C6_capacity_maintain": {
                "ir": {"cost_0.0_bps": {"information_ratio": -0.484752},
                       "cost_22.185_bps": {"information_ratio": -0.947859}}},
        },
    }


def _write(tmp_path, name, obj):
    path = os.path.join(str(tmp_path), name)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh)
    return path


# ------------------------------------------------------------------ 1. it is pointed at the corpus

def test_the_instrument_is_pointed_at_the_30y_corpus():
    """The gap itself: the instrument must reference the 30-year evidence, and it must exist."""
    with open(os.path.join(ROOT, "tools", "verification_report.py"), encoding="utf-8") as fh:
        src = fh.read()
    assert "wave_30y" in src, "the instrument is not pointed at the 30-year evidence"
    assert os.path.exists(Y1_RECORD), "the 30-year record is missing"
    assert os.path.isdir(Y1_REPORTS), "the 30-year reports corpus is missing"
    assert len(glob.glob(os.path.join(Y1_REPORTS, "*.htm"))) >= 160
    assert WAVE_30Y_RECORD == Y1_RECORD
    assert WAVE_30Y_REPORTS_GLOB.endswith(os.path.join("reports", "*.htm"))


def test_the_record_is_loadable_and_carries_the_measured_horizon():
    book = load_long_horizon(Y1_RECORD)
    assert set(book["bots"]) == set(MEASURED_BOTS)
    fade = book["bots"]["Apex_FadeExtreme"]
    assert fade["measured_year_count"] == 28
    assert fade["missing_years"] == []
    assert abs(fade["net"] - (-14235.04)) < 0.01, fade["net"]
    assert fade["trades"] == 11721
    assert fade["net_measured"] is True
    assert "tick" in str(book["feed"]).lower(), "the feed must be stated (bar-modelled, not tick)"


def test_the_existing_reports_mechanism_reads_the_30y_corpus():
    """``reports_glob`` — the mechanism that already existed — now consumes the 30-year corpus."""
    trades, source = load_book({"reports_glob": os.path.join(Y1_REPORTS, "*.htm"),
                                "contract_size": 100000.0})
    assert source == "mt5_reports"
    fade = [t for t in trades if t.bot == "Apex_FadeExtreme"]
    assert len(fade) == 11721
    assert abs(sum(t.pnl for t in fade) - (-14235.04)) < 0.01
    split = realised_carried_split(fade)["totals"]
    assert abs(split["realised_net"] - (-14268.22)) < 0.01, split["realised_net"]
    assert abs(split["carried_net"] - 33.18) < 0.01, split["carried_net"]


# ------------------------------------------------------------------ 2. None is NOT MEASURED, never 0

def test_a_zero_trade_book_is_not_measured_never_zero():
    """``Apex_QuoteLadder``: 0 trades in all 28 measured years. ``0.00`` is an empty book."""
    book = load_long_horizon(Y1_RECORD)
    assert "Apex_QuoteLadder" in book["bots"], "the record must carry the empty-book bot"
    q = book["bots"]["Apex_QuoteLadder"]
    assert q["net"] is None, "0 trades is NOT MEASURED, never 0.0"
    assert q["net"] is not 0.0 and q["net"] != 0
    assert q["net_measured"] is False
    assert q["trades"] == 0
    assert q["measured_year_count"] == 28, "the EA ran all 28 years; the BOOK is what is empty"
    assert all(v["net"] is None for v in q["per_year"].values()), \
        "a 0-trade year has NO measured P&L, so its net must be None, never 0.0"
    assert q["not_measured_reason"] and "0 trades" in q["not_measured_reason"].lower()
    assert "NOT MEASURED" in render_long_horizon(book)


def test_a_zero_written_into_the_record_is_still_refused(tmp_path):
    """The real defect-catcher: a producer that writes ``0.0`` for an empty book must not be read
    as a 0.0 P&L. 0 trades is an empty book however the summary spells it."""
    with open(Y1_RECORD, encoding="utf-8") as fh:
        raw = json.load(fh)
    q = raw["bots"]["Apex_QuoteLadder"]
    q["totals"]["net_profit_sum_over_measured_years"] = 0.0        # the coercion being tested
    q["totals"]["performance"] = "MEASURED"
    book = load_long_horizon(_write(tmp_path, "Y1_zeroed.json", raw))
    assert "Apex_QuoteLadder" in book["bots"]
    b = book["bots"]["Apex_QuoteLadder"]
    assert b["net"] is None, "0 trades is NOT MEASURED even when the summary says 0.0"
    assert b["net_measured"] is False
    assert b["trades"] == 0
    assert all(v["net"] is None for v in b["per_year"].values())


def test_a_zero_trade_report_in_the_corpus_is_not_a_0_00_result():
    """The corpus's own QuoteLadder reports declare 0 trades; the reconciliation must read that as
    an EMPTY BOOK (NOT MEASURED), never reconcile it against a fabricated 0.00."""
    book = load_long_horizon(Y1_RECORD)
    rec = reconcile_long_horizon(book, os.path.join(Y1_REPORTS, "*.htm"))
    assert set(rec["bots"]) == set(MEASURED_BOTS)
    q = rec["bots"]["Apex_QuoteLadder"]
    assert q["reports_empty_book"] is True
    assert q["reports_net"] is None, "0 declared trades is an empty book, never 0.00"
    assert q["record_net"] is None
    assert q["reconciled"] is True, "None reconciles against None; 0.00 must not be invented"
    assert len(q["zero_trade_report_years"]) == 28


# ------------------------------------------------------------------ 3. MISSING years, not losses

def test_missing_years_are_missing_not_losses():
    book = load_long_horizon(Y1_RECORD)
    assert "Apex_GoldTrend" in book["bots"]
    g = book["bots"]["Apex_GoldTrend"]
    assert g["missing_years"] == GOLD_MISSING, g["missing_years"]
    assert g["measured_year_count"] == 23, "XAUUSD data begins 2004: 23 measured years, not 28"
    assert g["measured_years"] == list(range(2004, 2027))
    for y in GOLD_MISSING:
        assert y not in g["measured_years"]
        assert y not in g["per_year"], "a MISSING year must be absent, never a 0.0 row"
    assert abs(g["net"] - 2011.35) < 0.01, g["net"]


def test_the_summary_divides_by_measured_years_not_the_calendar_span():
    """``11/23`` is right; ``11/28`` is the defect this unit exists to catch."""
    book = load_long_horizon(Y1_RECORD)
    summary = long_horizon_summary(book)
    assert "Apex_GoldTrend" in summary["by_id"]
    g = summary["by_id"]["Apex_GoldTrend"]
    assert g["measured_year_count"] == 23
    assert g["missing_year_count"] == 5
    assert g["positive_years"] == 11
    assert g["positive_year_ratio"] == "11/23"
    text = render_long_horizon(book, summary)
    assert "11/23" in text
    assert "11/28" not in text, "the denominator is the MEASURED years, never the calendar span"
    assert "MISSING" in text
    for y in GOLD_MISSING:
        assert str(y) in text, "the MISSING years must be named"
    assert "never a loss" in text


def test_a_missing_year_is_never_counted_as_a_losing_year():
    """GoldTrend: 11 positive of 23 measured. Counting the 5 missing years as losses would read
    11/28 and, worse, add 5 fabricated losing years to the book."""
    book = load_long_horizon(Y1_RECORD)
    summary = long_horizon_summary(book)
    assert "Apex_GoldTrend" in summary["by_id"]
    g = summary["by_id"]["Apex_GoldTrend"]
    assert g["negative_years"] == 12, "23 measured - 11 positive = 12; the 5 MISSING are not losses"
    assert g["negative_years"] + g["positive_years"] == 23
    assert g["negative_years"] + g["positive_years"] != 28


# ------------------------------------------------------------------ 4. the price-only label

def test_the_dcc_run_carries_its_price_only_label(tmp_path):
    run = dcc_long_horizon(_write(tmp_path, "Y2.json", _price_only_dcc_record()))
    assert run["label"] == "PRICE-ONLY"
    assert run["price_only"] is True
    text = render_dcc_run(run)
    assert "PRICE-ONLY" in text
    assert "price-only" in text.lower()
    assert str(run["filing_driven_variant"]).upper().startswith("NOT MEASURED"), \
        "the filing-driven variant must stay NOT MEASURED; it must not be upgraded to a number"


def test_the_dcc_run_is_never_presented_as_filing_driven(tmp_path):
    run = dcc_long_horizon(_write(tmp_path, "Y2.json", _price_only_dcc_record()))
    text = render_dcc_run(run).lower()
    assert "fabrication" in text
    assert "this run is price-only" in text
    # The only place 'filing-driven' may appear is as the NOT MEASURED variant.
    assert "filing-driven variant: not measured" in text


def test_an_unlabelled_dcc_run_is_refused(tmp_path):
    """A record that declares no label must be REFUSED: an unlabelled run cannot be reported."""
    raw = _price_only_dcc_record()
    del raw["labelling"]["variant"]
    with pytest.raises(ValueError) as exc:
        dcc_long_horizon(_write(tmp_path, "Y2_unlabelled.json", raw))
    assert "label" in str(exc.value).lower()
    assert "fabrication" in str(exc.value).lower()


def test_the_dcc_run_exposes_the_measured_cost_information_ratio(tmp_path):
    run = dcc_long_horizon(_write(tmp_path, "Y2.json", _price_only_dcc_record()))
    assert run["cluster_count"] == 2
    c3 = run["clusters"]["C3_supply_procurement"]["ir"]
    assert abs(c3["cost_22.185_bps"]["information_ratio"] - (-0.544158)) < 1e-9
    assert abs(c3["cost_0.0_bps"]["information_ratio"] - (-0.436072)) < 1e-9


def test_the_real_dcc_record_carries_the_label():
    """Against the real record when this host has it (the sibling ``dcc-phase-signals`` repo)."""
    path = _dcc_record_path()
    if path is None:
        pytest.skip("no DCC wave_30y/Y2.json on this host")
    run = dcc_long_horizon(path)
    assert run["label"] == "PRICE-ONLY"
    assert run["price_only"] is True
    assert run["cluster_count"] == 8
    assert "PRICE-ONLY" in render_dcc_run(run)
    common = run["windows"]["common"]
    assert abs(float(common["years"]) - 30.69) < 0.01


# ------------------------------------------------------------------ 5. the corpus reconciles

def test_the_reports_corpus_reconciles_with_the_record():
    book = load_long_horizon(Y1_RECORD)
    rec = reconcile_long_horizon(book, os.path.join(Y1_REPORTS, "*.htm"))
    assert set(rec["bots"]) == set(MEASURED_BOTS)
    fade = rec["bots"]["Apex_FadeExtreme"]
    assert fade["reports_present"] == 28
    assert fade["years_without_report"] == []
    assert abs(fade["reports_net"] - (-14235.04)) < 0.01
    assert abs(fade["reports_net"] - fade["record_net"]) < 0.01
    assert fade["reconciled"] is True


def test_a_short_corpus_is_detected_and_named(tmp_path):
    """The DETECTOR must flag a corpus that is SHORT of the record — that is the construct under
    test, not today's file count. The live corpus is now COMPLETE (every bot carries all 28
    measured years), so this test builds a SYNTHETIC short corpus: every report for the two bots
    EXCEPT their 2024 report, copied into a tmp dir, and points the detector at that glob. A missing
    year is MISSING, never a zero — the detector must name the absent year, refuse to reconcile it,
    and must not hide the gap behind the record's own net."""
    book = load_long_horizon(Y1_RECORD)
    short_dir = os.path.join(str(tmp_path), "reports")
    os.makedirs(short_dir)
    copied = 0
    for bot_id in ("Apex_SessionBreak", "Apex_ExecutionAC"):
        for src in sorted(glob.glob(os.path.join(Y1_REPORTS, bot_id + "_*.htm"))):
            if os.path.basename(src).endswith("_2024.htm"):
                continue                          # the year this synthetic corpus is deliberately short of
            shutil.copy(src, os.path.join(short_dir, os.path.basename(src)))
            copied += 1
    assert copied == 54, copied                   # 2 bots x 27 years (28 measured minus 2024)
    rec = reconcile_long_horizon(book, os.path.join(short_dir, "*.htm"))
    assert set(rec["bots"]) == set(MEASURED_BOTS)
    for bot_id in ("Apex_SessionBreak", "Apex_ExecutionAC"):
        b = rec["bots"][bot_id]
        assert b["reports_present"] == 27, b["reports_present"]
        assert 2024 in b["years_without_report"], b["years_without_report"]
        assert b["reconciled"] is False
        assert abs(b["record_net"] - b["reports_net"]) > 1.0, "the gap must not be hidden"
    assert rec["all_reconciled"] is False


def test_the_gold_missing_years_are_zero_trade_reports_not_measured_years():
    """The corpus carries 1999-2003 gold reports with 0 trades (bars=0). They are NOT MEASURED and
    must never be counted into GoldTrend's 23 measured years."""
    book = load_long_horizon(Y1_RECORD)
    rec = reconcile_long_horizon(book, os.path.join(Y1_REPORTS, "*.htm"))
    assert set(rec["bots"]) == set(MEASURED_BOTS)
    gold = rec["bots"]["Apex_GoldTrend"]
    assert gold["reports_present"] == 23
    assert gold["record_measured_year_count"] == 23
    assert gold["zero_trade_report_years"] == GOLD_MISSING
    assert gold["years_without_report"] == []
    assert gold["reconciled"] is True


# ------------------------------------------------------------------ 6. honesty / CLI

def test_the_rendered_long_horizon_report_is_clean_under_the_claim_auditor():
    book = load_long_horizon(Y1_RECORD)
    text = render_long_horizon(book)
    assert ca.audit_text(text) == [], ca.audit_text(text)


def test_the_long_horizon_render_states_the_feed_and_the_iron_rule():
    text = render_long_horizon(load_long_horizon(Y1_RECORD))
    assert "1-minute OHLC" in text
    assert "NOT a tick feed" in text
    assert NOT_MEASURED in text


def test_cli_prints_the_long_horizon_summary(capsys):
    assert main(["--long-horizon", Y1_RECORD]) == 0
    out = capsys.readouterr().out
    assert "Apex_GoldTrend" in out
    assert "11/23" in out
    assert "11/28" not in out
    assert "Apex_QuoteLadder" in out
    assert NOT_MEASURED in out
    assert "MISSING" in out


def test_cli_reconciles_the_corpus(capsys):
    """The CLI's ``--reconcile`` reports the CURRENT truth on the real corpus: the evidence is
    COMPLETE — the two bots whose 2024 reports were once absent now carry all 28 measured years and
    every bot reconciles. The per-bot names must still appear in the printed reconciliation."""
    assert main(["--long-horizon", Y1_RECORD, "--reconcile"]) == 0
    out = capsys.readouterr().out
    assert "Apex_SessionBreak" in out
    assert "Apex_ExecutionAC" in out
    normalized = out.replace("True", "true").replace("False", "false")
    assert '"all_reconciled": true' in normalized
    # the current truth on the real corpus: the former short bots now carry all 28 reports.
    book = load_long_horizon(Y1_RECORD)
    rec = reconcile_long_horizon(book, os.path.join(Y1_REPORTS, "*.htm"))
    for bot_id in ("Apex_SessionBreak", "Apex_ExecutionAC"):
        assert rec["bots"][bot_id]["reports_present"] == 28, rec["bots"][bot_id]["reports_present"]
        assert rec["bots"][bot_id]["years_without_report"] == []
        assert rec["bots"][bot_id]["reconciled"] is True
    assert rec["all_reconciled"] is True


def test_cli_prints_the_dcc_run_with_its_label(capsys, tmp_path):
    path = _write(tmp_path, "Y2.json", _price_only_dcc_record())
    assert main(["--dcc", path]) == 0
    out = capsys.readouterr().out
    assert "PRICE-ONLY" in out
    assert "C3_supply_procurement" in out


def test_cli_refuses_a_bad_long_horizon_record(tmp_path):
    bad = _write(tmp_path, "bad.json", {"unit": "Y1"})
    assert main(["--long-horizon", bad]) == 2
