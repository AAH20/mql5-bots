"""CLI + Markdown playbook for the GTM (ICP attraction / pipeline / growth) layer.

All commercial numbers are ILLUSTRATIVE planning values — not verified buyers,
pricing or proceeds.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from . import allocate as allocate_mod
from . import channels as channels_mod
from . import growth as growth_mod
from . import pipeline as pipe_mod
from . import robust as robust_mod
from .icp import (ATTRACTION_WEIGHTS, ICPS, ICP_BY_ID, PRODUCTS, attraction_index,
                  rank_icps)

DISCLAIMER = ("ILLUSTRATIVE planning model — NOT verified buyers, pricing, demand or signed "
              "contracts; ranges are assumptions to be replaced by measured data.")


def _utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def cmd_icp(args) -> int:
    if args.rank:
        print(json.dumps(rank_icps(), indent=2))
        return 0
    print(json.dumps([{"id": i["id"], "name": i["name"], "segment": i["segment"],
                       "products": i["products"],
                       "price_anchor_usd_illustrative": i["price_anchor_usd"],
                       "cycle_days_illustrative": i["cycle_days_illustrative"]}
                      for i in ICPS], indent=2))
    return 0


def cmd_pipeline(args) -> int:
    out = pipe_mod.time_to_contracts(args.contracts, squads=args.squads,
                                     parallel_per_squad=args.parallel,
                                     cycle_days=args.cycle_days, win_rate=args.win_rate)
    out["illustrative"] = True
    print(json.dumps(out, indent=2))
    return 0


def cmd_growth(args) -> int:
    out = growth_mod.project(new_buyers_month=args.new_per_month,
                             new_buyers_growth_monthly=args.growth,
                             panels_per_buyer=args.panels_per_buyer,
                             avg_price_usd=args.avg_price,
                             commission_rate=args.commission,
                             months=args.months)
    if not args.trajectory:
        out = {k: v for k, v in out.items() if k != "trajectory"}
    print(json.dumps(out, indent=2))
    return 0


def cmd_channels(args) -> int:
    print(json.dumps(channels_mod.coverage(), indent=2))
    return 0


def cmd_plan(args) -> int:
    out = allocate_mod.desk_plan(squads=args.squads, parallel_per_squad=args.parallel)
    print(json.dumps(out, indent=2))
    return 0


def cmd_robust(args) -> int:
    out = {
        "illustrative": True,
        "rank_robustness": robust_mod.rank_robustness(),
        "capacity_plan": robust_mod.capacity_plan(),
        "scenarios": robust_mod.scenarios(),
        "sensitivity": robust_mod.sensitivity(),
        "pipeline_scenarios": robust_mod.pipeline_scenarios(),
        "pipeline_sensitivity": robust_mod.pipeline_sensitivity(),
        "required_growth": robust_mod.required_growth(args.target_usd, args.months),
    }
    print(json.dumps(out, indent=2))
    return 0


def report() -> dict:
    g = growth_mod.project()
    g_summary = {k: v for k, v in g.items() if k != "trajectory"}
    return {
        "generated_at": _utcnow(),
        "illustrative": True,
        "disclaimer": DISCLAIMER,
        "icp_count": len(ICPS),
        "icp_ids": [i["id"] for i in ICPS],
        "attraction_weights": ATTRACTION_WEIGHTS,
        "attraction_ranking": rank_icps(),
        "products": PRODUCTS,
        "parallel_contracts_example_n": 12,
        "pipeline_example": pipe_mod.parallel_vs_serial(12),
        "capacity_example": pipe_mod.capacity_table(ns=(1, 2, 4, 8, 12), squads_list=(3, 6, 12),
                                                    parallel=2.0),
        "growth_example": g_summary,
        "attraction_robustness": robust_mod.rank_robustness(),
        "capacity_plan": robust_mod.capacity_plan(),
        "growth_scenarios": robust_mod.scenarios(),
        "growth_sensitivity": robust_mod.sensitivity(),
        "growth_required_50000_usd_36m": robust_mod.required_growth(50000, 36),
        "desk_plan": allocate_mod.desk_plan(),
        "channel_coverage": channels_mod.coverage(),
        "pipeline_scenarios": robust_mod.pipeline_scenarios(),
        "pipeline_sensitivity": robust_mod.pipeline_sensitivity(),
    }


def build_playbook() -> str:
    ranked = rank_icps()
    lines = ["# GTM — ICP attraction, time to parallel contracts, growth rate", "",
             "> **" + DISCLAIMER + "**", "",
             "## Measured state on disk (not a model)", "",
             "- Three listings live 2026-12-26: Panel_Journal (221537, $39), Panel_Enforcement "
             "(221540, $59), Panel_News (221541, $79); Seller profile verified. No sales or "
             "reviews measured yet.",
             "- Four panel `.ex5` files compiled 0 errors, 0 warnings on 2026-12-19 13:53.",
             "- Listing screenshots: PASS for Panel_Journal, Panel_News, Panel_Enforcement; "
             "Panel_Risk is a candidate only (BLOCKED — see dist/MODERATION_PREFLIGHT.md).",
             "- No sales and no reviews exist: there is no listing to measure. Every number "
             "below is planning arithmetic.",
             "- Open gates: Panel_Risk screenshot (BLOCKED - fails SLOT 1); confirm the "
             "short-description cap and screenshot spec on the live form: "
             "dist/MODERATION_PREFLIGHT.md.",
             "",
             "## Product ladder (on-disk list prices)", "",
             "| Panel | Name | Price USD | Category | Job |", "|---|---|---|---|---|"]
    for p in PRODUCTS:
        lines.append("| %s | %s | %d | %s | %s |" % (
            p["id"], p["name"], p["price_usd"], p["category"], p["job"]))

    lines += ["", "## ICP registry (%d profiles)" % len(ICPS), "",
              "| ID | Profile | Segment | Who | Core pain | First product |",
              "|---|---|---|---|---|---|"]
    for i in ICPS:
        lines.append("| %s | %s | %s | %s | %s | %s |" % (
            i["id"], i["name"], i["segment"], i["who"], i["pain"], i["products"][0]))

    lines += ["", "## Attraction index (0-100; tier A >= 75, B >= 55, C below)", "",
              "Weights: " + ", ".join("%s=%d" % (k, v) for k, v in ATTRACTION_WEIGHTS.items()),
              "",
              "| Rank | ICP | Profile | Score | Tier | First product | Factor scores (0-10) |",
              "|---|---|---|---|---|---|---|"]
    for n, r in enumerate(ranked, 1):
        icp = ICP_BY_ID[r["icp_id"]]
        fac = ", ".join("%s %d" % (k, icp["attraction"][k]) for k in ATTRACTION_WEIGHTS)
        lines.append("| %d | %s | %s | %d | %s | %s | %s |" % (
            n, r["icp_id"], r["name"], r["score"], r["tier"], r["top_product"], fac))

    rob = robust_mod.rank_robustness()
    lines += ["", "### Rank robustness (declared band)", "",
              rob["assumption"], "",
              "| ICP | base rank | median | p10 | p90 | worst | P(#1) | P(top 3) |",
              "|---|---|---|---|---|---|---|---|"]
    for r in rob["rows"]:
        lines.append("| %s | %d | %d | %d | %d | %d | %.3f | %.3f |" % (
            r["icp_id"], r["base_rank"], r["rank_median"], r["rank_p10"], r["rank_p90"],
            r["rank_max"], r["prob_top1"], r["prob_top3"]))
    lines += ["", "Most likely #1 in the declared band: **%s**." % rob["most_likely_top1"]]

    lines += ["", "## Attraction play, in rank order (trigger -> keyword -> entry offer -> proof)", ""]
    for n, r in enumerate(ranked, 1):
        i = ICP_BY_ID[r["icp_id"]]
        lines.append("### %d. %s — %s — %d (%s)" % (n, i["id"], i["name"], r["score"], r["tier"]))
        lines.append("- **Who:** " + i["who"])
        lines.append("- **Products:** %s — price anchor $%d, %d-day cycle (illustrative)" % (
            ", ".join(i["products"]), i["price_anchor_usd"], i["cycle_days_illustrative"]))
        lines.append("- **Pain:** " + i["pain"])
        lines.append("- **Triggers:** " + "; ".join(i["triggers"]))
        lines.append("- **Market keywords:** " + ", ".join(i["market_keywords"]))
        lines.append("- **Channels:** " + "; ".join(i["channels"]))
        lines.append("- **Entry offer:** " + i["entry_offer"])
        lines.append("- **Proof assets:** " + "; ".join(i["proof"]))
        lines.append("- **Disqualifiers:** " + "; ".join(i["disqualifiers"]))
        lines.append("")

    lines += ["## Time to parallel contracts (illustrative)", "",
              "A contract = one paid licence (a Market purchase or a direct-channel sale). "
              "Model: `cycles = ceil(n / (squads x parallel x win_rate))`, "
              "`days = ramp + cycles x cycle_days` (deterministic expectation).",
              "",
              "| parallel conversations / squad | active slots | cycles | days | months | days saved vs 1x |",
              "|---|---|---|---|---|---|"]
    for r in pipe_mod.parallel_vs_serial(12):
        lines.append("| %s | %s | %s | %s | %s | %s |" % (
            r["parallel_per_squad"], r["active_slots"], r["cycles"], r["days"],
            r["months"], r["days_saved_vs_1x"]))
    lines += ["", "### Capacity grid — months to N contracts (parallel = 2.0, illustrative)", "",
              "| squads | N=1 | N=2 | N=4 | N=8 | N=12 |", "|---|---|---|---|---|---|"]
    grid = pipe_mod.capacity_table(ns=(1, 2, 4, 8, 12), squads_list=(3, 6, 12), parallel=2.0)
    for s in (3, 6, 12):
        cells = {row["n"]: row["months"] for row in grid if row["squads"] == s}
        lines.append("| %d | %s | %s | %s | %s | %s |" % (
            s, cells.get(1), cells.get(2), cells.get(4), cells.get(8), cells.get(12)))

    plan = robust_mod.capacity_plan()
    lines += ["", "### Squads needed for a deadline (parallel = 2.0, 12 squads available)", "",
              "| Deadline (months) | cycles available | N=12 | N=25 | N=50 |",
              "|---|---|---|---|---|"]
    pm = {}
    for row in plan["rows"]:
        pm.setdefault(row["months"], {})[row["target_n"]] = row
    for m in sorted(pm):
        cells = []
        for n in (12, 25, 50):
            r = pm[m].get(n)
            if r is None or r["squads_required"] is None:
                cells.append("-")
            elif r["feasible"]:
                cells.append(str(r["squads_required"]))
            else:
                cells.append("%d (short %d)" % (r["squads_required"], r["squads_shortfall"]))
        lines.append("| %d | %d | %s | %s | %s |" % (
            m, next(iter(pm[m].values()))["cycles_available"], cells[0], cells[1], cells[2]))

    ps = robust_mod.pipeline_scenarios()
    lines += ["", "### Parallel-contract scenarios — months to N contracts (squads 12, parallel 1.0)",
              "", ps["definitions"], "",
              "| N | conservative | base | upside |", "|---|---|---|---|"]
    by_ps = {}
    for r in ps["rows"]:
        by_ps.setdefault(r["target_n"], {})[r["scenario"]] = r
    for n in ps["targets"]:
        cells = ["%.1f mo (%d d)" % (by_ps[n][s]["months"], by_ps[n][s]["days"])
                 for s in ("conservative", "base", "upside")]
        lines.append("| %d | %s | %s | %s |" % (n, cells[0], cells[1], cells[2]))
    psv = robust_mod.pipeline_sensitivity()
    lines += ["", "### What moves days to %d contracts (one-at-a-time swing)" % psv["target_n"], "",
              "| Parameter | low | high | days at low | days at high | swing days | share of max |",
              "|---|---|---|---|---|---|---|"]
    for r in psv["rows"]:
        lines.append("| %s | %g | %g | %d | %d | %d | %.1f%% |" % (
            r["parameter"], r["low"], r["high"], r["days_at_low"], r["days_at_high"],
            r["swing_days"], 100.0 * (r["share_of_max_swing"] or 0.0)))

    dp = allocate_mod.desk_plan()
    lines += ["", "## Desk plan — 12 squads across the 8 ICPs (illustrative)", "",
              "Two declared apportionments of the same 12 squads: weight = attraction score "
              "(attraction); weight = attraction score / 100 x net per slot-day (value). "
              "Largest-remainder (Hamilton). Expected contracts/month = squads x parallel x "
              "win_rate x (30.44 / cycle_days); net/month = contracts x price anchor x "
              "(1 - commission); first win = ramp + the ICP's cycle.", "",
              "| ICP | Attraction | Net/sale $ | Cycle d | $/slot-day | Squads (attraction) | "
              "Squads (value) | Contracts/month | Net/month $ | First win d |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for r in dp["rows"]:
        lines.append("| %s | %d | %.2f | %g | %.2f | %d | %d | %.2f | %.2f | %d |" % (
            r["icp_id"], r["attraction_score"], r["net_per_sale_usd"], r["cycle_days"],
            r["net_per_slot_day_usd"], r["squads_attraction"], r["squads_value"],
            r["expected_contracts_month_attraction"], r["expected_net_month_attraction_usd"],
            r["first_win_days"]))
    ta, tv = dp["totals_attraction"], dp["totals_value"]
    lines += ["", "Totals — attraction-weighted: **%s contracts/month**, **$%s net/month**; "
              "value-weighted: **%s contracts/month**, **$%s net/month**. First possible paid "
              "contract: **%s** in **%s days** (ramp + that ICP's cycle)." % (
                  ta["contracts_month"], ta["net_month_usd"], tv["contracts_month"],
                  tv["net_month_usd"], dp["first_win_icp"], dp["first_win_days_min"])]

    cov = channels_mod.coverage()
    lines += ["", "## Channel coverage — where the 8 ICPs are reachable (illustrative)", "",
              "Derived from the declared channels on each ICP record; attraction mass = sum of "
              "the attraction scores a channel reaches, and share is of the summed ICP score "
              "(%d), so shares sum above 100%% where channels overlap." % cov["totals"]["score_total"],
              "",
              "| Channel | ICPs | Count | Attraction mass | Mass share | Tier A ICPs |",
              "|---|---|---|---|---|---|"]
    for r in cov["rows"]:
        lines.append("| %s | %s | %d | %d | %.1f%% | %s |" % (
            r["channel"], ", ".join(r["icps"]), r["icp_count"], r["attraction_mass"],
            100.0 * r["mass_share"], ", ".join(r["tier_a_icps"]) or "-"))
    tt = cov["totals"]
    lines += ["", "Totals: %d ICPs across %d channels, %d memberships (mean %.2f per ICP; max "
              "overlap %d; single-channel ICPs: %s). Largest mass: **%s**." % (
                  tt["icps"], tt["channels"], tt["memberships"], tt["mean_channels_per_icp"],
                  tt["max_membership_overlap"], ", ".join(tt["single_channel_icps"]) or "none",
                  tt["max_mass_channel"])]

    g = growth_mod.project()
    a = g["assumptions"]
    lines += ["", "## Growth-rate model (monthly compounding, illustrative)", "",
              "Assumptions: new buyers/month **%s**, monthly growth in new buyers **%s**, "
              "panels per buyer **%s**, average list price **$%s**, commission **%s**, "
              "horizon **%s months**." % (
                  a["new_buyers_month"], a["new_buyers_growth_monthly"],
                  a["panels_per_buyer"], a["avg_price_usd"], a["commission_rate"], a["months"]),
              "",
              "- buyers at month %s: **%s**" % (a["months"], g["buyers_end"]),
              "- units at month %s: **%s**" % (a["months"], g["units_end"]),
              "- net proceeds, cumulative: **$%s** (month %s alone: **$%s**)" % (
                  g["net_proceeds_end_usd"], a["months"], g["net_month_last_usd"]),
              "- last-month growth: **%s** · annualised growth of monthly net proceeds: **%s**" % (
                  g["monthly_growth_last"], g["cagr_annual"]),
              "- milestones: first sale month **%s**, $1,000 net month **%s**, "
              "$5,000 net month **%s**, $10,000 net month **%s**" % (
                  g["milestones"].get("first_sale_month"),
                  g["milestones"].get("net_1k_usd_month"),
                  g["milestones"].get("net_5k_usd_month"),
                  g["milestones"].get("net_10k_usd_month")),
              ""]

    scen = robust_mod.scenarios()
    lines += ["### Scenarios (declared assumption sets)", "", scen["definitions"], "",
              "| Scenario | new buyers/mo | growth/mo | panels/buyer | buyers month %d | net cumulative | annualised growth |" % scen["months"],
              "|---|---|---|---|---|---|---|"]
    for s in scen["scenarios"]:
        lines.append("| %s | %s | %.2f%% | %s | %s | $%s | %s |" % (
            s["scenario"], s["new_buyers_month"], 100.0 * s["new_buyers_growth_monthly"],
            s["panels_per_buyer"], s["buyers_end"], s["net_proceeds_end_usd"],
            s["cagr_annual"]))
    sens = robust_mod.sensitivity()
    lines += ["", "### One-at-a-time swing in month-36 cumulative net", "", sens["note"], "",
              "| Parameter | low | high | net at low | net at high | swing | share of max |",
              "|---|---|---|---|---|---|---|"]
    for r in sens["rows"]:
        lines.append("| %s | %s | %s | $%s | $%s | $%s | %s |" % (
            r["parameter"], r["low"], r["high"], r["net_end_at_low_usd"],
            r["net_end_at_high_usd"], r["swing_usd"], r["share_of_max_swing"]))
    gr = robust_mod.required_growth(50000, 36)
    lines += ["", "Growth needed for **$50,000** cumulative net by month 36: **%s** per month "
              "in new buyers (base assumption %s; reachable: %s)." % (
                  gr.get("growth_needed"), a["new_buyers_growth_monthly"], gr["reachable"]),
              "",
              "## Replace every assumption with measured data", "",
              "| Assumption | Where the measured number will come from |",
              "|---|---|",
              "| new buyers per month | MQL5 Seller Statistics: sales per product per day |",
              "| panels per buyer | product-level sales split per buyer, same statistics page |",
              "| price mix | share of each panel in the sales statistics |",
              "| win rate, cycle days | mailbox: first touch date to purchase notification |",
              "| reach | Market view and download counters per listing |",
              "| review demand | reviews and rating on the product page (none today) |",
              "",
              "A visual, self-contained version of this playbook is `dist/ICP_ATTRACTION.html` "
              "(rebuild: `python3 -m mql5bots.gtm.cli page --out dist/ICP_ATTRACTION.html`). "
              "A PDF print of it is `dist/ICP_ATTRACTION.pdf` (same command plus "
              "`--pdf dist/ICP_ATTRACTION.pdf`; needs a local Chrome/Chromium). "
              "Each panel submission kit (`dist/<Panel>/<Panel>_SUBMISSION_KIT.pdf`) carries the "
              "attraction ranking as an internal, ILLUSTRATIVE appendix page and appends those "
              "PDF pages after the kit pages (rebuild: `python3 "
              "dist/_generator/build_submission_kits.py`).",
              "",
              "## Listing bridge (compliant, no figures)",
              "",
              "The internal page itself is not uploaded to MQL5 Market: rule IV.3 forbids money "
              "and profit figures and IV.10 forbids external links. The listing carries a "
              "buyer-facing \"Who this is for\" block instead "
              "(`src/mql5bots/gtm/listing_copy.py`, mapping in `LEAD_ICP`), appended to each "
              "panel's FULL DESCRIPTION in `dist/<Panel>/listing.txt` and "
              "`SUBMISSION_PAYLOAD.txt` FIELD 3, and copied into the kit paste pages by the kit "
              "generator. The kit appendix stays marked NOT PART OF THE MQL5 MARKET SUBMISSION "
              "AND NOT UPLOADED.",
              "",
              "_Replace every assumption with measured pipeline data before using any figure "
              "externally._",
              ""]
    return "\n".join(lines)


def cmd_page(args) -> int:
    from .page import build_page

    text = build_page()
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text, encoding="utf-8")
    info = {"illustrative": True, "out": args.out, "bytes": len(text.encode("utf-8")),
            "icps": len(ICPS), "sections": ["state", "ladder", "ranking", "robustness", "cards",
                                            "pipeline", "desk", "channels", "growth", "scenarios",
                                            "sensitivity"]}
    if getattr(args, "pdf", None):
        from .page import render_pdf

        info["pdf"] = render_pdf(args.out, args.pdf)
    print(json.dumps(info))
    return 0


def cmd_playbook(args) -> int:
    md = build_playbook()
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(md, encoding="utf-8")
    print(md)
    return 0


def cmd_report(args) -> int:
    out = report()
    text = json.dumps(out, indent=2)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="gtm", description="ICP attraction / pipeline / growth (illustrative)")
    sub = p.add_subparsers(dest="cmd", required=True)

    ic = sub.add_parser("icp")
    ic.add_argument("--rank", action="store_true", help="print the attraction ranking JSON")

    pl = sub.add_parser("pipeline")
    pl.add_argument("--contracts", type=int, required=True)
    pl.add_argument("--squads", type=int, default=pipe_mod.DEFAULTS["squads"])
    pl.add_argument("--parallel", type=float, default=pipe_mod.DEFAULTS["parallel_per_squad"])
    pl.add_argument("--cycle-days", type=int, default=pipe_mod.DEFAULTS["cycle_days"])
    pl.add_argument("--win-rate", type=float, default=pipe_mod.DEFAULTS["win_rate"])

    gr = sub.add_parser("growth")
    gr.add_argument("--new-per-month", type=float, default=growth_mod.DEFAULTS["new_buyers_month"])
    gr.add_argument("--growth", type=float, default=growth_mod.DEFAULTS["new_buyers_growth_monthly"])
    gr.add_argument("--panels-per-buyer", type=float, default=growth_mod.DEFAULTS["panels_per_buyer"])
    gr.add_argument("--avg-price", type=float, default=growth_mod.DEFAULTS["avg_price_usd"])
    gr.add_argument("--commission", type=float, default=growth_mod.DEFAULTS["commission_rate"])
    gr.add_argument("--months", type=int, default=growth_mod.DEFAULTS["months"])
    gr.add_argument("--trajectory", action="store_true")

    pb = sub.add_parser("playbook")
    pb.add_argument("--out", default=None)

    pg = sub.add_parser("page")
    pg.add_argument("--out", default="dist/ICP_ATTRACTION.html")
    pg.add_argument("--pdf", default=None, help="also print the page to this PDF with headless Chrome")

    rp = sub.add_parser("report")
    rp.add_argument("--out", default=None)

    rb = sub.add_parser("robust")
    rb.add_argument("--target-usd", type=float, default=50000.0)
    rb.add_argument("--months", type=int, default=36)

    pln = sub.add_parser("plan")
    pln.add_argument("--squads", type=int, default=12)
    pln.add_argument("--parallel", type=float, default=1.0)

    sub.add_parser("channels")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return {"icp": cmd_icp, "pipeline": cmd_pipeline, "growth": cmd_growth, "robust": cmd_robust,
            "plan": cmd_plan, "channels": cmd_channels, "playbook": cmd_playbook,
            "page": cmd_page, "report": cmd_report}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
