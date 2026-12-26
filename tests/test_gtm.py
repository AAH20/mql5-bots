"""GTM layer tests: ICP attraction index, parallel-contract time, growth model, CLI."""
from __future__ import annotations

import json
import os
import re
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_HERE)
for _p in (_REPO_ROOT, os.path.join(_REPO_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.gtm import cli  # noqa: E402
from mql5bots.gtm import allocate as allocate_mod  # noqa: E402
from mql5bots.gtm import channels as channels_mod  # noqa: E402
from mql5bots.gtm import robust as robust_mod  # noqa: E402
from mql5bots.gtm.growth import project  # noqa: E402
from mql5bots.gtm.icp import (ATTRACTION_WEIGHTS, ICPS, PRODUCTS, attraction_index,  # noqa: E402
                              product_by_id, rank_icps)
from mql5bots.gtm.pipeline import (capacity_table, parallel_vs_serial,  # noqa: E402
                                   time_to_contracts)


def test_icp_registry_shape():
    assert len(ICPS) == 8
    assert len({i["id"] for i in ICPS}) == 8
    assert len(PRODUCTS) == 4
    assert len({p["id"] for p in PRODUCTS}) == 4
    assert sum(ATTRACTION_WEIGHTS.values()) == 100
    ids = {p["id"] for p in PRODUCTS}
    for i in ICPS:
        for k in ("id", "name", "segment", "who", "pain", "triggers", "channels",
                  "market_keywords", "entry_offer", "proof", "price_anchor_usd",
                  "cycle_days_illustrative", "disqualifiers", "products"):
            assert i.get(k), (i["id"], k)
        assert set(i["attraction"]) == set(ATTRACTION_WEIGHTS), i["id"]
        assert all(0 <= v <= 10 for v in i["attraction"].values()), i["id"]
        assert all(p in ids for p in i["products"]), i["id"]


def test_product_ladder_prices_are_the_list_prices():
    assert {p["id"]: p["price_usd"] for p in PRODUCTS} == {
        "Panel_Journal": 39, "Panel_Risk": 49, "Panel_Enforcement": 59, "Panel_News": 79,
    }
    assert product_by_id("Panel_News")["price_usd"] == 79


def test_attraction_index_is_weighted_and_sorted():
    ranked = rank_icps()
    assert len(ranked) == 8
    assert ranked == sorted(ranked, key=lambda r: (-r["score"], r["icp_id"]))
    for r in ranked:
        icp = next(i for i in ICPS if i["id"] == r["icp_id"])
        expect = int(round(sum(ATTRACTION_WEIGHTS[k] * icp["attraction"][k]
                               for k in ATTRACTION_WEIGHTS) / 10.0))
        assert r["score"] == expect
        tier = "A" if expect >= 75 else ("B" if expect >= 55 else "C")
        assert r["tier"] == tier
    # The two tier-A profiles and the strongest first
    a_ids = [r["icp_id"] for r in ranked if r["tier"] == "A"]
    assert a_ids == ["ICP-02", "ICP-01"]
    assert ranked[0]["icp_id"] == "ICP-02" and ranked[0]["score"] >= 75
    assert attraction_index(next(i for i in ICPS if i["id"] == "ICP-02"))["score"] == 82


def test_pipeline_monotonic_in_capacity_and_win_rate():
    base = time_to_contracts(12, squads=6, parallel_per_squad=1)["days"]
    assert time_to_contracts(12, squads=12, parallel_per_squad=1)["days"] <= base
    assert time_to_contracts(12, squads=6, parallel_per_squad=2)["days"] <= base
    assert time_to_contracts(12, win_rate=0.16)["days"] <= time_to_contracts(12, win_rate=0.08)["days"]
    assert time_to_contracts(4)["days"] <= time_to_contracts(12)["days"]
    assert time_to_contracts(0)["days"] == 0
    zero = time_to_contracts(5, win_rate=0.0)
    assert zero["days"] is None and "no contracts projected" in zero["note"]
    none = time_to_contracts(5, squads=0)
    assert none["days"] is None and "no capacity" in none["note"]


def test_parallel_vs_serial_and_capacity_table():
    rows = parallel_vs_serial(12, parallels=(1, 2, 3))
    assert [r["parallel_per_squad"] for r in rows] == [1, 2, 3]
    assert rows[1]["days"] <= rows[0]["days"] and rows[2]["days"] <= rows[1]["days"]
    assert rows[1]["days_saved_vs_1x"] >= 0
    grid = capacity_table(ns=(1, 2, 4, 8, 12), squads_list=(3, 6, 12), parallel=2.0)
    assert len(grid) == 15
    m3 = [r["months"] for r in grid if r["squads"] == 3 and r["n"] == 12][0]
    m12 = [r["months"] for r in grid if r["squads"] == 12 and r["n"] == 12][0]
    assert m12 <= m3


def test_growth_projection_illustrative():
    g = project()
    assert g["illustrative"] is True and "NOT verified" in g["disclaimer"]
    assert len(g["trajectory"]) == 36
    assert g["buyers_end"] > 0 and g["net_proceeds_end_usd"] > 0
    assert g["trajectory"][0]["month"] == 1 and g["trajectory"][-1]["month"] == 36
    # first month = 8 buyers x 1.25 panels x $56.50 x (1 - 0.20)
    assert g["trajectory"][0]["net_usd"] == round(8 * 1.25 * 56.5 * 0.8, 2)
    assert g["cagr_annual"] is not None and g["cagr_annual"] > 0
    assert g["milestones"]["first_sale_month"] == 1
    hi = project(new_buyers_month=16.0)
    assert hi["net_proceeds_end_usd"] > g["net_proceeds_end_usd"]
    no_sales = project(new_buyers_month=0)
    assert no_sales["buyers_end"] == 0 and no_sales["net_proceeds_end_usd"] == 0
    assert no_sales["cagr_annual"] is None
    faster = project(new_buyers_growth_monthly=0.06)
    assert faster["cagr_annual"] > g["cagr_annual"]


def test_cli_gtm(tmp_path, capsys):
    assert cli.main(["icp", "--rank"]) == 0
    ranked = json.loads(capsys.readouterr().out)
    assert ranked[0]["icp_id"] == "ICP-02" and ranked[0]["score"] == 82

    assert cli.main(["icp"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed) == 8

    assert cli.main(["pipeline", "--contracts", "12", "--parallel", "2"]) == 0
    p = json.loads(capsys.readouterr().out)
    assert p["illustrative"] is True and p["months"] and p["days"]

    assert cli.main(["growth", "--months", "12"]) == 0
    gr = json.loads(capsys.readouterr().out)
    assert gr["illustrative"] is True and "trajectory" not in gr

    rep = tmp_path / "gtm_model.json"
    assert cli.main(["report", "--out", str(rep)]) == 0
    capsys.readouterr()
    data = json.loads(rep.read_text(encoding="utf-8"))
    assert data["illustrative"] is True and data["icp_count"] == 8
    assert "NOT verified" in data["disclaimer"]
    for key in ("attraction_robustness", "capacity_plan", "growth_scenarios",
                "growth_sensitivity", "growth_required_50000_usd_36m", "desk_plan",
                "channel_coverage", "pipeline_scenarios", "pipeline_sensitivity"):
        assert key in data, key

    assert cli.main(["channels"]) == 0
    cj = json.loads(capsys.readouterr().out)
    assert cj["illustrative"] is True and len(cj["rows"]) == 10

    assert cli.main(["plan", "--squads", "12"]) == 0
    pj = json.loads(capsys.readouterr().out)
    assert pj["illustrative"] is True and pj["squads"] == 12
    assert sum(r["squads_attraction"] for r in pj["rows"]) == 12
    assert sum(r["squads_value"] for r in pj["rows"]) == 12

    assert cli.main(["robust", "--target-usd", "50000", "--months", "36"]) == 0
    rj = json.loads(capsys.readouterr().out)
    assert rj["illustrative"] is True and len(rj["rank_robustness"]["rows"]) == 8
    assert len(rj["capacity_plan"]["rows"]) == 12
    assert [s["scenario"] for s in rj["scenarios"]["scenarios"]] == ["conservative", "base", "upside"]
    assert len(rj["sensitivity"]["rows"]) == 4
    assert rj["required_growth"]["reachable"] is True

    md_path = tmp_path / "GTM.md"
    assert cli.main(["playbook", "--out", str(md_path)]) == 0
    capsys.readouterr()
    md = md_path.read_text(encoding="utf-8")
    assert "ILLUSTRATIVE" in md and "ICP registry (8 profiles)" in md
    assert "Attraction index" in md and "Time to parallel contracts" in md
    assert "Growth-rate model" in md
    assert "Measured state on disk" in md
    assert "dist/ICP_ATTRACTION.html" in md


def test_page_is_self_contained_and_built_from_the_gtm_layer(tmp_path, capsys):
    out = tmp_path / "ICP_ATTRACTION.html"
    assert cli.main(["page", "--out", str(out)]) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["illustrative"] is True and info["icps"] == 8
    doc = out.read_text(encoding="utf-8")
    assert doc.startswith("<!DOCTYPE html>") and doc.rstrip().endswith("</html>")
    for icp in ICPS:
        assert icp["id"] in doc and icp["name"] in doc, icp["id"]
    assert "Attraction index" in doc and "Time to parallel contracts" in doc
    assert "Growth-rate model" in doc and "ILLUSTRATIVE" in doc
    assert "<svg class=\"chart\"" in doc
    # enhancement rung: robustness, deadline inverse, scenarios, sensitivity
    assert "Attraction rank robustness" in doc and "id=\"robust\"" in doc
    assert "Squads needed for a deadline" in doc
    assert "Scenarios (declared assumption sets)" in doc
    assert "What moves month-36 net" in doc
    assert "Desk plan" in doc and "id=\"desk\"" in doc
    assert "Channel coverage" in doc and "id=\"channels\"" in doc
    assert "Parallel-contract scenarios" in doc
    assert "What moves days to 12 contracts" in doc
    assert doc.count("<section") == doc.count("</section>") >= 9
    # offline: no external scripts, styles, fonts or links
    assert "http://" not in doc and "https://" not in doc
    assert "<script" not in doc and "<link" not in doc
    # generated from the ranking: the top two cards come in rank order
    cards = doc.split("ICP cards, in attraction order", 1)[1]
    assert cards.index("ICP-02") < cards.index("ICP-01")
    # the growth model's illustrative figures are in the page
    g = project()
    assert format(g["net_proceeds_end_usd"], ",.2f") in doc
    assert format(g["buyers_end"], ",.2f") in doc


def test_page_prints_to_pdf_when_chrome_is_present(tmp_path, capsys):
    """`page --pdf` prints the same HTML via headless Chrome (skipped without Chrome)."""
    from mql5bots.gtm import page as page_mod

    try:
        page_mod.find_chrome()
    except RuntimeError:
        pytest.skip("no local Chrome/Chromium available for headless print-to-pdf")
    html = tmp_path / "page.html"
    pdf = tmp_path / "page.pdf"
    assert cli.main(["page", "--out", str(html), "--pdf", str(pdf)]) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["pdf"]["bytes"] == pdf.stat().st_size and pdf.stat().st_size > 20000
    data = pdf.read_bytes()
    assert data[:5] == b"%PDF-" and b"%%EOF" in data[-64:]
    boxes = re.findall(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]", data)
    assert boxes, "no /MediaBox in the printed PDF"
    width, height = map(float, boxes[0])
    assert width > height, "expected landscape A4 from the page's @page rule"
    pages = len(re.findall(rb"/Type\s*/Page[^s]", data))
    assert pages >= 4
    # the print-only rules (smaller type, forced break before the pipeline) are in the HTML
    html_text = html.read_text(encoding="utf-8")
    assert "@page{size:A4 landscape" in html_text and "@media print" in html_text


def test_submission_kits_carry_the_icp_appendix_and_the_appended_page():
    """Each Panel_* kit PDF = kit pages + internal ICP appendix page + the ICP page PDF pages."""
    pypdf = pytest.importorskip("pypdf")
    from mql5bots.gtm.icp import rank_icps

    dist = os.path.join(_REPO_ROOT, "dist")
    icp_pdf = os.path.join(dist, "ICP_ATTRACTION.pdf")
    if not os.path.exists(icp_pdf):
        pytest.skip("ICP_ATTRACTION.pdf is not rendered in this checkout")
    n_icp = len(pypdf.PdfReader(icp_pdf).pages)
    for panel in ("Panel_Journal", "Panel_Risk", "Panel_News", "Panel_Enforcement"):
        html_path = os.path.join(dist, panel, panel + "_SUBMISSION_KIT.html")
        pdf_path = os.path.join(dist, panel, panel + "_SUBMISSION_KIT.pdf")
        with open(html_path, encoding="utf-8") as fh:
            html_doc = fh.read()
        assert "Appendix - ICP attraction page (internal, illustrative)" in html_doc
        assert "NOT UPLOADED" in html_doc and "ILLUSTRATIVE" in html_doc
        for row in rank_icps():
            assert row["icp_id"] in html_doc
        reader = pypdf.PdfReader(pdf_path)
        assert len(reader.pages) >= n_icp + 5
        appendix = reader.pages[-n_icp - 1].extract_text() or ""
        assert "ICP attraction page" in appendix and "INTERNAL" in appendix and panel in appendix
        assert "Planning arithmetic only" in (reader.pages[-1].extract_text() or "")


def test_rank_robustness_is_seeded_bounded_and_base_consistent():
    r1 = robust_mod.rank_robustness(draws=400, seed=11)
    r2 = robust_mod.rank_robustness(draws=400, seed=11)
    assert r1 == r2, "robustness must be deterministic for a fixed seed"
    assert r1["illustrative"] is True and len(r1["rows"]) == 8
    base_rank = {r["icp_id"]: n for n, r in enumerate(rank_icps(), 1)}
    for row in r1["rows"]:
        assert row["base_rank"] == base_rank[row["icp_id"]]
        assert 1 <= row["rank_p10"] <= row["rank_median"] <= row["rank_p90"] <= 8
        assert 0.0 <= row["prob_top1"] <= 1.0 and 0.0 <= row["prob_top3"] <= 1.0
        assert row["prob_top1"] <= row["prob_top3"]
    assert sum(row["prob_top1"] for row in r1["rows"]) == pytest.approx(1.0, abs=0.01)
    assert r1["most_likely_top1"] == "ICP-02"
    # the default record is the declared seed/draws band
    d = robust_mod.rank_robustness()
    assert d["seed"] == 42 and d["draws"] == 2000 and d["jitter"] == 1


def test_squads_needed_is_the_inverse_of_time_to_contracts():
    r = robust_mod.squads_needed(12, 9, parallel_per_squad=2.0)
    assert r["squads_required"] == 4 and r["feasible"] is True and r["squads_shortfall"] == 0
    days = time_to_contracts(12, squads=4, parallel_per_squad=2.0)["days"]
    assert days <= 9 * robust_mod.DAYS_PER_MONTH
    short = robust_mod.squads_needed(12, 3, parallel_per_squad=2.0)
    assert short["squads_required"] == 13 and short["feasible"] is False
    assert short["squads_shortfall"] == 1
    none = robust_mod.squads_needed(12, 0.2)
    assert none["squads_required"] is None and none["feasible"] is False
    plan = robust_mod.capacity_plan()
    assert len(plan["rows"]) == 12 and plan["illustrative"] is True
    cell = next(x for x in plan["rows"] if x["months"] == 6 and x["target_n"] == 12)
    assert cell["squads_required"] == 7 and cell["feasible"] is True


def test_growth_scenarios_are_declared_and_ordered():
    s = robust_mod.scenarios()
    assert s["illustrative"] is True
    names = [x["scenario"] for x in s["scenarios"]]
    assert names == ["conservative", "base", "upside"]
    base = project()
    by = {x["scenario"]: x for x in s["scenarios"]}
    assert by["base"]["net_proceeds_end_usd"] == pytest.approx(base["net_proceeds_end_usd"])
    assert by["base"]["buyers_end"] == pytest.approx(base["buyers_end"])
    assert (by["conservative"]["net_proceeds_end_usd"] < by["base"]["net_proceeds_end_usd"]
            < by["upside"]["net_proceeds_end_usd"])
    assert by["conservative"]["new_buyers_growth_monthly"] == 0.0
    assert by["upside"]["new_buyers_growth_monthly"] == 0.06


def test_required_growth_solves_the_target_and_reports_unreachable_as_none():
    r = robust_mod.required_growth(50000, 36)
    assert r["illustrative"] is True and r["reachable"] is True
    g = r["growth_needed"]
    net = project(new_buyers_growth_monthly=g, months=36)["net_proceeds_end_usd"]
    assert net == pytest.approx(50000, rel=1e-3)
    assert 0 < g < 0.10
    far = robust_mod.required_growth(1e14, 36)
    assert far["reachable"] is False and far["growth_needed"] is None
    assert "not reached" in far["note"]


def test_sensitivity_is_sorted_and_swings_recompute():
    s = robust_mod.sensitivity()
    rows = s["rows"]
    assert s["illustrative"] is True and len(rows) == 4
    swings = [r["swing_usd"] for r in rows]
    assert swings == sorted(swings, reverse=True)
    assert rows[0]["parameter"] == "new_buyers_growth_monthly"
    for r in rows:
        assert r["swing_usd"] == pytest.approx(
            abs(r["net_end_at_high_usd"] - r["net_end_at_low_usd"]), abs=0.02)
        assert r["share_of_max_swing"] is not None and 0 < r["share_of_max_swing"] <= 1.0
    hi = project(new_buyers_growth_monthly=0.06)["net_proceeds_end_usd"]
    lo = project(new_buyers_growth_monthly=0.0)["net_proceeds_end_usd"]
    top = next(r for r in rows if r["parameter"] == "new_buyers_growth_monthly")
    assert top["net_end_at_low_usd"] == pytest.approx(lo) and top["net_end_at_high_usd"] == pytest.approx(hi)


def test_icp_economics_uses_the_price_anchor_and_commission():
    econ = allocate_mod.icp_economics()
    assert len(econ) == 8
    by = {r["icp_id"]: r for r in econ}
    for r in econ:
        assert r["net_per_sale_usd"] == pytest.approx(r["price_anchor_usd"] * 0.8, abs=0.02)
        assert r["net_per_slot_day_usd"] == pytest.approx(
            r["net_per_sale_usd"] / r["cycle_days"], abs=0.02)
    assert by["ICP-02"]["attraction_score"] == 82 and by["ICP-02"]["tier"] == "A"
    vals = [r["net_per_slot_day_usd"] for r in econ]
    assert vals == sorted(vals, reverse=True)


def test_apportion_is_hamilton_and_sums_to_the_squads():
    w = {"a": 5.0, "b": 3.0, "c": 2.0}
    assert allocate_mod.apportion(w, 10) == {"a": 5, "b": 3, "c": 2}
    assert sum(allocate_mod.apportion({"a": 1, "b": 1, "c": 1}, 2).values()) == 2
    assert allocate_mod.apportion({"a": 1, "b": 1, "c": 1}, 2) == {"a": 1, "b": 1, "c": 0}
    assert allocate_mod.apportion({"a": 0.0, "b": 1.0}, 4) == {"a": 0, "b": 4}
    assert allocate_mod.apportion(w, 0) == {"a": 0, "b": 0, "c": 0}


def test_desk_plan_apportions_12_squads_and_recomputes_totals():
    dp = allocate_mod.desk_plan()
    rows = dp["rows"]
    assert dp["illustrative"] is True and dp["squads"] == 12
    assert sum(r["squads_attraction"] for r in rows) == 12
    assert sum(r["squads_value"] for r in rows) == 12
    for key, sq_key in (("totals_attraction", "squads_attraction"),
                        ("totals_value", "squads_value")):
        rate = dp["parallel_per_squad"] * dp["win_rate"]
        contracts = sum(r[sq_key] * rate * (allocate_mod.DAYS_PER_MONTH / r["cycle_days"])
                        for r in rows)
        net = sum(r[sq_key] * rate * (allocate_mod.DAYS_PER_MONTH / r["cycle_days"])
                  * r["net_per_sale_usd"] for r in rows)
        assert dp[key]["contracts_month"] == pytest.approx(contracts, abs=0.01)
        assert dp[key]["net_month_usd"] == pytest.approx(net, abs=0.05)
    assert dp["first_win_icp"] == "ICP-06" and dp["first_win_days_min"] == 10
    assert dp["totals_value"]["net_month_usd"] > dp["totals_attraction"]["net_month_usd"]
    assert sorted(r["squads_attraction"] for r in rows) == [1, 1, 1, 1, 2, 2, 2, 2]


def test_channel_coverage_is_derived_from_the_declared_channels():
    c = channels_mod.coverage()
    assert c["illustrative"] is True and len(c["rows"]) == 10
    score = {icp["id"]: attraction_index(icp)["score"] for icp in ICPS}
    assert c["totals"]["score_total"] == sum(score.values())
    assert c["totals"]["memberships"] == sum(len(i["channels"]) for i in ICPS)
    by = {r["channel"]: r for r in c["rows"]}
    ms = by["MQL5 Market search"]
    assert ms["icps"] == ["ICP-01", "ICP-02", "ICP-03", "ICP-04", "ICP-06"]
    assert ms["attraction_mass"] == sum(score[i] for i in ms["icps"])
    assert ms["mass_share"] == pytest.approx(
        ms["attraction_mass"] / sum(score.values()), abs=1e-4)
    assert ms["tier_a_icps"] == ["ICP-01", "ICP-02"]
    assert by["Broker channel"]["icp_count"] == 5
    assert by["Broker channel"]["tier_a_icps"] == ["ICP-02"]
    masses = [r["attraction_mass"] for r in c["rows"]]
    assert masses == sorted(masses, reverse=True)
    assert c["totals"]["max_membership_overlap"] == 3
    assert c["totals"]["single_channel_icps"] == []
    for m in c["icp_matrix"]:
        assert m["channel_count"] == len(m["channels"]) >= 2
    assert c["rows"][0]["channel"] == "MQL5 Market search" == c["totals"]["max_mass_channel"]
    with pytest.raises(KeyError):
        channels_mod.channel_of("a channel nobody declared")


def test_pipeline_scenarios_recompute_from_the_declared_assumption_sets():
    ps = robust_mod.pipeline_scenarios()
    assert ps["illustrative"] is True and ps["squads"] == 12
    assert ps["parallel_per_squad"] == 1.0
    by = {(r["scenario"], r["target_n"]): r for r in ps["rows"]}
    assert set(by) == {(s, n) for s in ("conservative", "base", "upside") for n in (12, 25, 50)}
    import math
    for (name, n), r in by.items():
        cycles = int(math.ceil(n / (ps["squads"] * ps["parallel_per_squad"] * r["win_rate"])))
        assert r["cycles"] == cycles
        assert r["days"] == r["ramp_days"] + cycles * r["cycle_days"]
        assert r["months"] == pytest.approx(r["days"] / robust_mod.DAYS_PER_MONTH, abs=0.05)
    b = by[("base", 12)]
    assert (b["win_rate"], b["cycle_days"], b["ramp_days"]) == (0.08, 14, 7)
    assert b["days"] == 189 and b["months"] == 6.2
    assert by[("conservative", 12)]["days"] > b["days"] > by[("upside", 12)]["days"]
    assert by[("conservative", 25)]["months"] == 37.0 and by[("upside", 50)]["months"] == 11.7


def test_pipeline_sensitivity_is_sorted_and_recomputes_days():
    pv = robust_mod.pipeline_sensitivity()
    assert pv["illustrative"] is True and pv["target_n"] == 12
    assert pv["base_days"] == 189
    rows = pv["rows"]
    assert [r["parameter"] for r in rows] == ["win_rate", "cycle_days", "parallel_per_squad",
                                              "ramp_days"]
    assert [r["swing_days"] for r in rows] == [224, 182, 112, 11]
    assert rows[0]["share_of_max_swing"] == 1.0
    for r in rows:
        assert r["swing_days"] == abs(r["days_at_high"] - r["days_at_low"])
        assert r["share_of_max_swing"] == pytest.approx(
            r["swing_days"] / rows[0]["swing_days"], abs=0.001)
    hi = time_to_contracts(12, squads=12, parallel_per_squad=1.0,
                           cycle_days=14, win_rate=0.12, ramp_days=7)["days"]
    assert rows[0]["days_at_high"] == hi == 133
