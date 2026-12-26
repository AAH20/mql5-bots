"""Self-contained HTML attraction page for the panel suite (generated, offline).

Built from the same gtm layer the CLI and docs read: one ICP registry, one
parallel-contract model, one growth model. No external scripts, fonts or images:
the file opens from disk with no network. Every commercial number is
ILLUSTRATIVE planning arithmetic, not a result.
"""
from __future__ import annotations

import html
import os
import shutil
import subprocess
import tempfile
from typing import Any, Dict, List

from . import allocate as allocate_mod
from . import channels as channels_mod
from . import growth as growth_mod
from . import pipeline as pipe_mod
from . import robust as robust_mod
from .icp import ATTRACTION_WEIGHTS, ICPS, ICP_BY_ID, PRODUCTS, rank_icps

# Measured-on-disk state for each product's listing screenshot (2026-12-19).
SHOT_STATE = {
    "Panel_Journal": ("PASS", "1280x720"),
    "Panel_Risk": ("BLOCKED - candidate only", "1280x720"),
    "Panel_News": ("PASS", "1280x720"),
    "Panel_Enforcement": ("PASS", "1280x720"),
}

TIER_CLASS = {"A": "tier-a", "B": "tier-b", "C": "tier-c"}

CSS = """
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:#0c1119;color:#e7edf6;font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif}
a{color:#37c2ff}
.wrap{max-width:1180px;margin:0 auto;padding:0 22px}
header.top{border-bottom:1px solid #1f2b3d;background:linear-gradient(180deg,#101a28,#0c1119);padding:34px 0 26px}
.kicker{letter-spacing:.14em;text-transform:uppercase;font-size:11px;color:#37c2ff;font-weight:700}
h1{font-size:30px;line-height:1.15;margin:8px 0 8px}
.lede{color:#a9b8cb;max-width:820px;margin:0 0 14px}
.disclaimer{border:1px solid #6b5311;background:#221d0c;color:#f0c95c;border-radius:8px;padding:10px 14px;font-size:13px;max-width:980px}
nav.toc{margin:18px 0 0;display:flex;flex-wrap:wrap;gap:8px}
nav.toc a{display:inline-block;text-decoration:none;color:#cfe3f7;border:1px solid #24344a;border-radius:999px;padding:4px 12px;font-size:12px}
nav.toc a:hover{border-color:#37c2ff}
section{padding:30px 0 6px}
h2{font-size:21px;margin:0 0 4px}
.sub{color:#8fa0b5;font-size:13px;margin:0 0 16px}
.grid{display:grid;gap:14px}
.g4{grid-template-columns:repeat(auto-fit,minmax(220px,1fr))}
.g2{grid-template-columns:repeat(auto-fit,minmax(360px,1fr))}
.card{background:#121a26;border:1px solid #1f2b3d;border-radius:12px;padding:16px 18px}
.card h3{margin:0 0 8px;font-size:16px}
.kpi .v{font-size:26px;font-weight:700;color:#fff;letter-spacing:-.01em}
.kpi .l{font-size:12px;color:#8fa0b5;text-transform:uppercase;letter-spacing:.06em}
.kpi .s{font-size:12px;color:#8fa0b5;margin-top:4px}
.state li{margin:5px 0;color:#cbd7e6}
.state b{color:#fff}
table{width:100%;border-collapse:collapse;font-size:13px}
th{text-align:left;color:#8fa0b5;font-weight:600;text-transform:uppercase;letter-spacing:.04em;font-size:11px;padding:7px 8px;border-bottom:1px solid #24344a}
td{padding:7px 8px;border-bottom:1px solid #1a2536;vertical-align:top}
tr:last-child td{border-bottom:none}
.num{font-variant-numeric:tabular-nums;white-space:nowrap}
.zebra tr:nth-child(even) td{background:#0f1723}
.chip{display:inline-block;border-radius:999px;padding:1px 9px;font-size:11px;font-weight:700;border:1px solid #2c3f58;color:#cfe3f7;background:#101a28;white-space:nowrap}
.tier-a{background:#0f2a1b;border-color:#1f6b43;color:#5be08f}
.tier-b{background:#2a2410;border-color:#6b5311;color:#f0c95c}
.tier-c{background:#1a1f2a;border-color:#2c3f58;color:#a9b8cb}
.bar{height:5px;border-radius:3px;background:#1c2a3c;margin-top:5px;overflow:hidden;min-width:64px}
.bar b{display:block;height:100%;background:linear-gradient(90deg,#1f8fd6,#37c2ff)}
.icp{padding:16px 18px}
.icp-top{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:2px}
.icp-id{font-size:12px;color:#37c2ff;font-weight:700;letter-spacing:.03em}
.icp h3{margin:2px 0 10px;font-size:17px;line-height:1.25}
.icp dl{margin:0;display:grid;grid-template-columns:92px 1fr;gap:5px 10px;font-size:13px}
.icp dt{color:#8fa0b5;text-transform:uppercase;font-size:10px;letter-spacing:.06em;padding-top:3px}
.icp dd{margin:0;color:#dbe5f1}
.icp ul{margin:0;padding-left:16px}
.icp ul li{margin:2px 0}
.kw{display:inline-block;font-size:11px;border:1px solid #24344a;border-radius:4px;padding:1px 6px;margin:1px 3px 1px 0;color:#a9c4df;background:#0e1826}
.anchor{margin-top:10px;padding-top:8px;border-top:1px solid #1f2b3d;font-size:12px;color:#8fa0b5}
.anchor b{color:#e7edf6}
.scroll{overflow-x:auto}
.note{font-size:12px;color:#8fa0b5;margin:10px 0 0}
svg.chart{width:100%;height:auto;display:block;background:#0f1723;border:1px solid #1f2b3d;border-radius:10px}
svg.chart text{fill:#8fa0b5;font-size:11px}
footer{border-top:1px solid #1f2b3d;margin-top:34px;padding:18px 0 40px;color:#7f8fa4;font-size:12px}
code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12px;color:#a9c4df}
@page{size:A4 landscape;margin:8mm}
@media print{
  *{-webkit-print-color-adjust:exact;print-color-adjust:exact}
  body{background:#0c1119;font-size:12px}
  nav.toc{display:none}
  .wrap{max-width:none;padding:0 2px}
  header.top{padding:8px 0 6px}
  .kicker{font-size:9px}
  h1{font-size:19px;line-height:1.12;margin:3px 0 4px}
  .lede{max-width:none;font-size:10.5px;margin:0 0 6px}
  .disclaimer{max-width:none;font-size:10px;padding:4px 8px;line-height:1.35}
  section{padding:8px 0 0}
  h2{font-size:15px;margin:0 0 2px}
  h3{font-size:12px;margin:9px 0 3px}
  .sub{font-size:10px;margin:0 0 5px}
  .state li{margin:2px 0;font-size:11.5px}
  .card{padding:8px 10px}
  .icp,.kpi,tr,svg.chart{break-inside:avoid;page-break-inside:avoid}
  h2,h3{break-after:avoid;page-break-after:avoid}
  .grid{gap:8px}
  .grid.g2{gap:8px}
  .icp{padding:8px 10px}
  .icp-top{margin-bottom:0}
  .icp h3{font-size:13px;margin:1px 0 5px}
  .icp dl{font-size:10px;grid-template-columns:70px 1fr;gap:2px 6px}
  .icp dt{font-size:8px}
  .icp ul{padding-left:13px}
  .icp ul li{margin:1px 0}
  .kw{font-size:9.5px;padding:0 4px}
  .anchor{font-size:9.5px;margin-top:5px;padding-top:4px}
  .chip{font-size:9.5px;padding:1px 7px}
  table{font-size:10px}
  th{font-size:8.5px;padding:3px 5px}
  td{padding:3px 5px}
  .kpi .v{font-size:19px}
  .kpi .l{font-size:9.5px}
  .kpi .s{font-size:9.5px}
  .note{font-size:9.5px;margin:5px 0 0}
  .scroll{overflow:visible}
  footer{margin-top:12px;padding:6px 0 0;font-size:9.5px}
  #pipeline{break-before:page;page-break-before:always}
  #cards{break-before:page;page-break-before:always}
  #channels{break-before:page;page-break-before:always}
  #growth{break-before:page;page-break-before:always}
  .keep{break-inside:avoid;page-break-inside:avoid}
}"""


def _e(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _ul(items) -> str:
    return "<ul>" + "".join("<li>%s</li>" % _e(x) for x in items) + "</ul>"


def _growth_svg(traj: List[Dict[str, Any]], width: int = 860, height: int = 220) -> str:
    """Inline SVG line of monthly net proceeds across the planning horizon."""
    if not traj:
        return ""
    vals = [float(r["net_usd"]) for r in traj]
    top = max(vals) or 1.0
    pad_l, pad_r, pad_t, pad_b = 56, 14, 14, 26
    pw, ph = width - pad_l - pad_r, height - pad_t - pad_b
    n = max(1, len(vals) - 1)
    pts = []
    for i, v in enumerate(vals):
        x = pad_l + pw * i / n
        y = pad_t + ph * (1.0 - v / top)
        pts.append("%.1f,%.1f" % (x, y))
    y0 = pad_t + ph
    lines = [
        '<svg class="chart" viewBox="0 0 %d %d" role="img" '
        'aria-label="Monthly net proceeds, illustrative planning model">' % (width, height),
        '<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#24344a" stroke-width="1"/>'
        % (pad_l, y0, width - pad_r, y0),
        '<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#24344a" stroke-width="1"/>'
        % (pad_l, pad_t, pad_l, y0),
        '<polyline fill="none" stroke="#37c2ff" stroke-width="2.2" points="%s"/>' % " ".join(pts),
        '<text x="%d" y="%d" text-anchor="end">$%s</text>'
        % (pad_l - 8, pad_t + 10, format(int(round(top)), ",")),
        '<text x="%d" y="%d" text-anchor="end">$0</text>' % (pad_l - 8, y0),
        '<text x="%d" y="%d" text-anchor="middle">month 1</text>' % (pad_l, height - 8),
        '<text x="%d" y="%d" text-anchor="end">month %d</text>'
        % (width - 4, height - 8, len(vals)),
    ]
    last_x = pad_l + pw
    last_y = pad_t + ph * (1.0 - vals[-1] / top)
    lines.append('<circle cx="%.1f" cy="%.1f" r="4" fill="#37c2ff"/>' % (last_x, last_y))
    lines.append('<text x="%.1f" y="%.1f" text-anchor="end">$%s</text>'
                 % (last_x - 6, last_y - 8, format(int(round(vals[-1])), ",")))
    lines.append("</svg>")
    return "".join(lines)


def build_page() -> str:
    """Return the complete, dependency-free HTML page as a string."""
    ranked = rank_icps()
    g = growth_mod.project()
    a = g["assumptions"]
    par = pipe_mod.parallel_vs_serial(12)
    grid = pipe_mod.capacity_table(ns=(1, 2, 4, 8, 12), squads_list=(3, 6, 12), parallel=2.0)
    rob = robust_mod.rank_robustness()
    plan = robust_mod.capacity_plan()
    scen = robust_mod.scenarios()
    sens = robust_mod.sensitivity()
    greq = robust_mod.required_growth(50000, 36)
    dp = allocate_mod.desk_plan()
    cov = channels_mod.coverage()
    p: List[str] = []

    p.append("<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\">")
    p.append("<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">")
    p.append("<title>MQL5 Panel Suite - ICP attraction, parallel contracts, growth (illustrative)</title>")
    p.append("<style>%s</style></head><body>" % CSS)

    # header
    p.append("<header class=\"top\"><div class=\"wrap\">")
    p.append("<div class=\"kicker\">MQL5 Market &middot; panel suite &middot; GTM surface</div>")
    p.append("<h1>Who the four panels are for, and how the pipeline compounds</h1>")
    p.append("<p class=\"lede\">Ideal customer profiles scored for attraction, the time to "
             "parallel contracts across the 12-squad motion, and the growth-rate model - all "
             "read from the gtm layer (<code>src/mql5bots/gtm</code>).</p>")
    p.append("<div class=\"disclaimer\"><b>ILLUSTRATIVE</b> planning model - NOT verified buyers, "
             "pricing, demand or signed contracts. No listing is live and no sales exist; every "
             "commercial number on this page is an assumption to be replaced by measured data.</div>")
    p.append("<nav class=\"toc\"><a href=\"#state\">Measured state</a><a href=\"#ladder\">Product ladder</a>"
             "<a href=\"#ranking\">Attraction ranking</a><a href=\"#robust\">Rank robustness</a>"
             "<a href=\"#cards\">ICP cards</a>"
             "<a href=\"#pipeline\">Parallel contracts</a><a href=\"#desk\">Desk plan</a>"
             "<a href=\"#channels\">Channels</a><a href=\"#growth\">Growth rate</a></nav>")
    p.append("</div></header>")

    # measured state
    p.append("<section id=\"state\" class=\"wrap\"><h2>Measured state on disk (not a model)</h2>")
    p.append("<p class=\"sub\">What is true on this host today - the only non-illustrative block.</p>")
    p.append("<div class=\"card state\"><ul>")
    p.append("<li><b>Three listings live</b> as of 2026-12-26: Panel_Journal (product 221537, "
             "$39), Panel_Enforcement (221540, $59), Panel_News (221541, $79); Seller profile "
             "verified. No sales or reviews measured yet.</li>")
    p.append("<li><b>Four panel <code>.ex5</code></b> compiled 0 errors, 0 warnings on 2026-12-19 13:53.</li>")
    p.append("<li><b>Listing screenshots:</b> PASS for Panel_Journal, Panel_News, Panel_Enforcement; "
             "Panel_Risk is a candidate only (BLOCKED - fails SLOT 1, do not upload).</li>")
    p.append("<li><b>No sales, no reviews:</b> the repository holds no transaction data. "
             "Every model output below is planning arithmetic.</li>")
    p.append("<li><b>Open gates:</b> Panel_Risk screenshot (BLOCKED - fails SLOT 1); confirm the "
             "short-description cap and screenshot spec on the live form - "
             "dist/MODERATION_PREFLIGHT.md.</li>")
    p.append("</ul></div></section>")

    # product ladder
    p.append("<section id=\"ladder\" class=\"wrap\"><h2>Product ladder (on-disk list prices)</h2>")
    p.append("<p class=\"sub\">Four read-only panels; $39 / $49 / $59 / $79; 20% Market commission.</p>")
    p.append("<div class=\"card scroll\"><table class=\"zebra\"><thead><tr><th>Panel</th><th>Name</th>"
             "<th>Price USD</th><th>Category</th><th>Job</th><th>Screenshot</th></tr></thead><tbody>")
    for pr in PRODUCTS:
        shot, _dims = SHOT_STATE.get(pr["id"], ("UNKNOWN", ""))
        cls = "chip" if shot == "PASS" else "chip tier-b"
        p.append("<tr><td><code>%s</code></td><td>%s</td><td class=\"num\">$%d</td><td>%s</td>"
                 "<td>%s</td><td><span class=\"%s\">%s</span></td></tr>" % (
                     _e(pr["id"]), _e(pr["name"]), pr["price_usd"], _e(pr["category"]),
                     _e(pr["job"]), cls, _e(shot)))
    p.append("</tbody></table></div></section>")

    # attraction ranking
    p.append("<section id=\"ranking\" class=\"wrap\"><h2>Attraction index (0-100)</h2>")
    p.append("<p class=\"sub\">Weights: %s &middot; tier A &ge; 75, B &ge; 55, C below. "
             "Profile factor scores 0-10, weighted sum / 10.</p>" % _e(
                 ", ".join("%s %d" % (k, v) for k, v in ATTRACTION_WEIGHTS.items())))
    p.append("<div class=\"card scroll\"><table class=\"zebra\"><thead><tr><th>#</th><th>ICP</th>"
             "<th>Profile</th><th>Score</th><th>Tier</th><th>Lead product</th>"
             "<th>Factor scores</th></tr></thead><tbody>")
    for n, r in enumerate(ranked, 1):
        icp = ICP_BY_ID[r["icp_id"]]
        factors = ", ".join("%s %d" % (k, icp["attraction"][k]) for k in ATTRACTION_WEIGHTS)
        p.append("<tr><td class=\"num\">%d</td><td><code>%s</code></td><td>%s</td>"
                 "<td class=\"num\"><b>%d</b><div class=\"bar\"><b style=\"width:%d%%\"></b></div></td>"
                 "<td><span class=\"chip %s\">%s</span></td><td><code>%s</code></td><td>%s</td></tr>" % (
                     n, _e(r["icp_id"]), _e(r["name"]), r["score"], r["score"],
                     TIER_CLASS.get(r["tier"], "chip"), _e(r["tier"]), _e(r["top_product"]),
                     _e(factors)))
    p.append("</tbody></table></div></section>")

    # attraction rank robustness
    p.append("<section id=\"robust\" class=\"wrap\"><h2>Attraction rank robustness (illustrative band)</h2>")
    p.append("<p class=\"sub\">Declared band: every 0-10 factor score is shifted by an independent "
             "integer in [-%d, +%d] (clipped to 0..10), %d seeded draws (seed %d). Planning "
             "scores, not measured data; this is not a confidence interval.</p>" % (
                 rob["jitter"], rob["jitter"], rob["draws"], rob["seed"]))
    p.append("<div class=\"card scroll\"><table class=\"zebra\"><thead><tr><th>ICP</th>"
             "<th>Base rank</th><th>Median rank</th><th>10th-90th pct</th><th>Worst rank</th>"
             "<th>P(#1)</th><th>P(top 3)</th><th>Score median (p10-p90)</th></tr></thead><tbody>")
    for r in rob["rows"]:
        p.append("<tr><td><code>%s</code></td><td class=\"num\">%d</td><td class=\"num\">%d</td>"
                 "<td class=\"num\">%d-%d</td><td class=\"num\">%d</td>"
                 "<td class=\"num\">%.1f%%</td><td class=\"num\">%.1f%%</td>"
                 "<td class=\"num\">%d (%d-%d)</td></tr>" % (
                     _e(r["icp_id"]), r["base_rank"], r["rank_median"], r["rank_p10"],
                     r["rank_p90"], r["rank_max"], 100.0 * r["prob_top1"],
                     100.0 * r["prob_top3"], r["score_median"], r["score_p10"], r["score_p90"]))
    p.append("</tbody></table></div>")
    _top = next(r for r in rob["rows"] if r["icp_id"] == rob["most_likely_top1"])
    p.append("<p class=\"note\">Most likely #1: <code>%s</code> in %.1f%% of draws "
             "(top-3 in %.1f%%); the base ranking's top two keep P(top 3) above 95%%. "
             "Source: <code>src/mql5bots/gtm/robust.py:rank_robustness</code>.</p>" % (
                 _e(rob["most_likely_top1"]), 100.0 * _top["prob_top1"],
                 100.0 * _top["prob_top3"]))
    p.append("</section>")

    # ICP cards
    p.append("<section id=\"cards\" class=\"wrap\"><h2>ICP cards, in attraction order</h2>")
    p.append("<p class=\"sub\">Each card: who, pain, triggers, channels, market keywords, entry offer, "
             "proof assets, disqualifiers.</p><div class=\"grid g2\">")
    for n, r in enumerate(ranked, 1):
        i = ICP_BY_ID[r["icp_id"]]
        p.append("<article class=\"card icp\" id=\"%s\">" % _e(i["id"]))
        p.append("<div class=\"icp-top\"><span class=\"icp-id\">%s &middot; #%d</span>"
                 "<span class=\"chip %s\">%s &middot; %d</span></div>" % (
                     _e(i["id"]), n, TIER_CLASS.get(r["tier"], "chip"), _e(r["tier"]), r["score"]))
        p.append("<h3>%s</h3>" % _e(i["name"]))
        p.append("<dl>")
        p.append("<dt>Who</dt><dd>%s</dd>" % _e(i["who"]))
        p.append("<dt>Pain</dt><dd>%s</dd>" % _e(i["pain"]))
        p.append("<dt>Triggers</dt><dd>%s</dd>" % _ul(i["triggers"]))
        p.append("<dt>Channels</dt><dd>%s</dd>" % _ul(i["channels"]))
        p.append("<dt>Keywords</dt><dd>%s</dd>" % "".join(
            "<span class=\"kw\">%s</span>" % _e(k) for k in i["market_keywords"]))
        p.append("<dt>Offer</dt><dd>%s</dd>" % _e(i["entry_offer"]))
        p.append("<dt>Proof</dt><dd>%s</dd>" % _ul(i["proof"]))
        p.append("<dt>Rules out</dt><dd>%s</dd>" % _ul(i["disqualifiers"]))
        p.append("</dl>")
        p.append("<div class=\"anchor\"><b>%s</b> &middot; price anchor $%d &middot; %d-day cycle "
                 "(illustrative) &middot; segment <code>%s</code></div>" % (
                     _e(", ".join(i["products"])), i["price_anchor_usd"],
                     i["cycle_days_illustrative"], _e(i["segment"])))
        p.append("</article>")
    p.append("</div></section>")

    # pipeline
    p.append("<section id=\"pipeline\" class=\"wrap\"><h2>Time to parallel contracts (illustrative)</h2>")
    p.append("<p class=\"sub\">A contract = one paid licence (Market purchase or direct-channel sale). "
             "cycles = ceil(n / (squads x parallel x win_rate)); days = ramp + cycles x cycle_days. "
             "Defaults: 12 squads, cycle 14 d, win rate 8%, ramp 7 d, n = 12.</p>")
    p.append("<div class=\"card scroll\"><table class=\"zebra\"><thead><tr><th>Parallel conversations / squad</th>"
             "<th>Active slots</th><th>Cycles</th><th>Days</th><th>Months</th>"
             "<th>Days saved vs 1x</th></tr></thead><tbody>")
    for r in par:
        p.append("<tr><td class=\"num\">%s</td><td class=\"num\">%s</td><td class=\"num\">%s</td>"
                 "<td class=\"num\">%s</td><td class=\"num\">%s</td><td class=\"num\">%s</td></tr>" % (
                     _e(r["parallel_per_squad"]), _e(r["active_slots"]), _e(r["cycles"]),
                     _e(r["days"]), _e(r["months"]), _e(r["days_saved_vs_1x"])))
    p.append("</tbody></table></div>")
    p.append("<h3 style=\"margin-top:18px\">Capacity grid - months to N contracts (parallel = 2.0)</h3>")
    p.append("<div class=\"card scroll\"><table class=\"zebra\"><thead><tr><th>Squads</th>"
             "<th>N=1</th><th>N=2</th><th>N=4</th><th>N=8</th><th>N=12</th></tr></thead><tbody>")
    for s in (3, 6, 12):
        cells = {row["n"]: row["months"] for row in grid if row["squads"] == s}
        p.append("<tr><td class=\"num\">%d</td>" % s + "".join(
            "<td class=\"num\">%s</td>" % _e(cells.get(n)) for n in (1, 2, 4, 8, 12)) + "</tr>")
    p.append("</tbody></table></div>")

    # inverse: squads needed for a deadline
    p.append("<h3 style=\"margin-top:18px\">Squads needed for a deadline (parallel = 2.0)</h3>")
    p.append("<p class=\"sub\">Inverse of the model: the squads required to fit the expected "
             "time to N contracts inside a deadline (12 squads available).</p>")
    p.append("<div class=\"card scroll\"><table class=\"zebra\"><thead><tr>"
             "<th>Deadline (months)</th><th>Cycles available</th><th>N=12</th><th>N=25</th>"
             "<th>N=50</th></tr></thead><tbody>")
    plan_by_month: Dict[int, Dict[int, Dict[str, Any]]] = {}
    for row in plan["rows"]:
        plan_by_month.setdefault(row["months"], {})[row["target_n"]] = row
    for m in sorted(plan_by_month):
        row_m = plan_by_month[m]
        cyc = next(iter(row_m.values()))["cycles_available"]
        cells_html = ""
        for n in (12, 25, 50):
            r = row_m.get(n)
            if r is None or r["squads_required"] is None:
                txt = "-"
            elif r["feasible"]:
                txt = "%d" % r["squads_required"]
            else:
                txt = "%d (short %d)" % (r["squads_required"], r["squads_shortfall"])
            cells_html += "<td class=\"num\">%s</td>" % _e(txt)
        p.append("<tr><td class=\"num\">%d</td><td class=\"num\">%d</td>%s</tr>" % (
            m, cyc, cells_html))
    p.append("</tbody></table></div>")
    p.append("<p class=\"note\">'short N' = more squads than the 12 available; '-' = no full "
             "cycle fits the deadline. Source: <code>robust.capacity_plan</code>.</p>")

    ps = robust_mod.pipeline_scenarios()
    p.append("<div class=\"keep\"><h3 style=\"margin-top:18px\">Parallel-contract scenarios (months to N contracts)</h3>")
    p.append("<p class=\"sub\">%s</p>" % _e(ps["definitions"]))
    p.append("<div class=\"card scroll\"><table class=\"zebra\"><thead><tr><th>Contracts N</th>"
             "<th>Conservative</th><th>Base</th><th>Upside</th></tr></thead><tbody>")
    _ps = {}
    for r in ps["rows"]:
        _ps.setdefault(r["target_n"], {})[r["scenario"]] = r
    for n in ps["targets"]:
        cells = []
        for name in ("conservative", "base", "upside"):
            r = _ps[n][name]
            cells.append("%.1f mo (%d d)" % (r["months"], r["days"]))
        p.append("<tr><td class=\"num\">%d</td><td class=\"num\">%s</td><td class=\"num\">%s</td>"
                 "<td class=\"num\">%s</td></tr>" % (n, cells[0], cells[1], cells[2]))
    p.append("</tbody></table></div>")

    psv = robust_mod.pipeline_sensitivity()
    p.append("<h3 style=\"margin-top:18px\">What moves days to %d contracts (one-at-a-time swing)</h3>"
             % psv["target_n"])
    p.append("<p class=\"sub\">%s; base %d days (%.1f months).</p>" % (
        _e(psv["note"]), psv["base_days"], psv["base_months"]))
    p.append("<div class=\"card scroll\"><table class=\"zebra\"><thead><tr><th>Parameter</th>"
             "<th>Low</th><th>High</th><th>Days at low</th><th>Days at high</th>"
             "<th>Swing days</th><th>Share of max</th></tr></thead><tbody>")
    for r in psv["rows"]:
        share = r["share_of_max_swing"] if r["share_of_max_swing"] is not None else 0.0
        p.append("<tr><td><code>%s</code></td><td class=\"num\">%s</td><td class=\"num\">%s</td>"
                 "<td class=\"num\">%d</td><td class=\"num\">%d</td><td class=\"num\">%d</td>"
                 "<td class=\"num\">%.0f%%<div class=\"bar\"><b style=\"width:%.0f%%\"></b></div>"
                 "</td></tr>" % (
                     _e(r["parameter"]), _e(r["low"]), _e(r["high"]),
                     r["days_at_low"], r["days_at_high"], r["swing_days"],
                     100.0 * share, 100.0 * share))
    p.append("</tbody></table></div>")
    p.append("</div></section>")

    # desk plan
    p.append("<section id=\"desk\" class=\"wrap\"><div class=\"keep\"><h2>Desk plan - 12 squads across the 8 ICPs (illustrative)</h2>")
    p.append("<p class=\"sub\">Two declared apportionments of the same 12 squads, sizes by largest "
             "remainder (Hamilton): weight = attraction score (attraction) and weight = attraction "
             "score / 100 x net per slot-day (value). Expected contracts/month = squads x parallel "
             "x win_rate x (30.44 / cycle days); net/month = contracts x price anchor x "
             "(1 - commission); first win = ramp + the ICP's cycle.</p>")
    p.append("<div class=\"card scroll\"><table class=\"zebra\"><thead><tr><th>ICP</th>"
             "<th>Attraction</th><th>Net/sale</th><th>Cycle d</th><th>$/slot-day</th>"
             "<th>Squads (attraction)</th><th>Squads (value)</th><th>Contracts/mo</th>"
             "<th>Net/mo</th><th>First win d</th></tr></thead><tbody>")
    for r in dp["rows"]:
        p.append("<tr><td><code>%s</code></td><td class=\"num\">%d</td><td class=\"num\">$%.2f</td>"
                 "<td class=\"num\">%g</td><td class=\"num\">$%.2f</td><td class=\"num\"><b>%d</b></td>"
                 "<td class=\"num\">%d</td><td class=\"num\">%.2f</td><td class=\"num\">$%s</td>"
                 "<td class=\"num\">%d</td></tr>" % (
                     _e(r["icp_id"]), r["attraction_score"], r["net_per_sale_usd"],
                     r["cycle_days"], r["net_per_slot_day_usd"], r["squads_attraction"],
                     r["squads_value"], r["expected_contracts_month_attraction"],
                     format(float(r["expected_net_month_attraction_usd"]), ",.2f"),
                     r["first_win_days"]))
    p.append("</tbody></table></div>")
    _ta, _tv = dp["totals_attraction"], dp["totals_value"]
    _topv = max(dp["rows"], key=lambda r: (r["squads_value"], r["icp_id"]))
    p.append("<p class=\"note\">Totals - attraction-weighted: <b>%.2f contracts/month</b>, "
             "<b>$%s net/month</b>; value-weighted: <b>%.2f contracts/month</b>, "
             "<b>$%s net/month</b>. First possible paid contract: <code>%s</code> in "
             "<b>%s days</b> (ramp + that ICP's cycle). The value apportionment puts %d of %d "
             "squads on <code>%s</code> (net/slot-day $%.2f) -- read it as a statement of that "
             "cycle and bundle assumption, not a forecast. Source: <code>allocate.desk_plan</code>.</p>" % (
                 _ta["contracts_month"], format(float(_ta["net_month_usd"]), ",.2f"),
                 _tv["contracts_month"], format(float(_tv["net_month_usd"]), ",.2f"),
                 _e(dp["first_win_icp"]), _e(dp["first_win_days_min"]),
                 _topv["squads_value"], dp["squads"], _e(_topv["icp_id"]),
                 _topv["net_per_slot_day_usd"]))
    p.append("</div></section>")

    # channel coverage
    p.append("<section id=\"channels\" class=\"wrap\"><h2>Channel coverage - where the 8 ICPs are reachable (illustrative)</h2>")
    p.append("<p class=\"sub\">Derived from the declared channels on each ICP record and the attraction "
             "score. Attraction mass = the sum of the scores a channel reaches; mass share is of the "
             "summed ICP score (%d), so shares sum above 100%% where channels overlap. No reach, cost "
             "or response rate is measured.</p>" % cov["totals"]["score_total"])
    p.append("<div class=\"card scroll\"><table class=\"zebra\"><thead><tr><th>Channel</th>"
             "<th>ICPs reached</th><th>Count</th><th>Attraction mass</th><th>Mass share</th>"
             "<th>Tier A ICPs</th></tr></thead><tbody>")
    for r in cov["rows"]:
        p.append("<tr><td><b>%s</b></td><td><code>%s</code></td><td class=\"num\">%d</td>"
                 "<td class=\"num\">%d</td><td class=\"num\">%.1f%%</td><td>%s</td></tr>" % (
                     _e(r["channel"]), _e(", ".join(r["icps"])), r["icp_count"],
                     r["attraction_mass"], 100.0 * r["mass_share"],
                     _e(", ".join(r["tier_a_icps"]) or "-")))
    p.append("</tbody></table></div>")
    tt = cov["totals"]
    p.append("<p class=\"note\">%d ICPs across %d channels, %d memberships (mean %.2f per ICP; "
             "max overlap %d; single-channel ICPs: %s). Largest mass: <b>%s</b>. "
             "Source: <code>channels.coverage</code>.</p>" % (
                 tt["icps"], tt["channels"], tt["memberships"], tt["mean_channels_per_icp"],
                 tt["max_membership_overlap"],
                 _e(", ".join(tt["single_channel_icps"]) or "none"), _e(tt["max_mass_channel"])))
    p.append("<div class=\"card scroll\"><table class=\"zebra\"><thead><tr><th>ICP</th>"
             "<th>Attraction</th><th>Tier</th><th>Channels (count)</th></tr></thead><tbody>")
    for m in cov["icp_matrix"]:
        p.append("<tr><td><code>%s</code></td><td class=\"num\">%d</td><td>%s</td>"
                 "<td>%s (%d)</td></tr>" % (
                     _e(m["icp_id"]), m["score"], _e(m["tier"]),
                     _e(", ".join(m["channels"])), m["channel_count"]))
    p.append("</tbody></table></div>")
    p.append("</section>")

    # growth
    p.append("<section id=\"growth\" class=\"wrap\"><h2>Growth-rate model (monthly compounding, illustrative)</h2>")
    p.append("<p class=\"sub\">Assumptions: new buyers/month <b>%s</b>, monthly growth in new buyers "
             "<b>%s</b>, panels per buyer <b>%s</b>, average list price <b>$%s</b>, commission "
             "<b>%s</b>, horizon <b>%s months</b>.</p>" % (
                 _e(a["new_buyers_month"]), _e(a["new_buyers_growth_monthly"]),
                 _e(a["panels_per_buyer"]), _e(a["avg_price_usd"]),
                 _e(a["commission_rate"]), _e(a["months"])))
    p.append("<div class=\"grid g4\">")
    kpis = [
        ("Buyers by month %d" % a["months"], format(g["buyers_end"], ",.2f"), "cumulative, illustrative"),
        ("Units by month %d" % a["months"], format(g["units_end"], ",.2f"),
         "panels per buyer %s" % a["panels_per_buyer"]),
        ("Net proceeds, cumulative", "$%s" % format(g["net_proceeds_end_usd"], ",.2f"),
         "after 20% Market commission"),
        ("Month %d alone" % a["months"], "$%s" % format(g["net_month_last_usd"], ",.2f"), "net proceeds"),
        ("Last-month growth", "{:.2%}".format(g["monthly_growth_last"]),
         "month %d vs %d" % (a["months"], a["months"] - 1)),
        ("Annualised growth", "{:.2%}".format(g["cagr_annual"]), "of monthly net proceeds"),
    ]
    for label, val, sub in kpis:
        p.append("<div class=\"card kpi\"><div class=\"l\">%s</div><div class=\"v\">%s</div>"
                 "<div class=\"s\">%s</div></div>" % (_e(label), _e(val), _e(sub)))
    p.append("</div>")
    p.append("<p class=\"note\">Milestones: first sale month <b>%s</b>, $1,000 net month <b>%s</b>, "
             "$5,000 net month <b>%s</b>, $10,000 net month <b>%s</b>. "
             "A missing milestone is shown as None, never invented.</p>" % (
                 _e(g["milestones"].get("first_sale_month")),
                 _e(g["milestones"].get("net_1k_usd_month")),
                 _e(g["milestones"].get("net_5k_usd_month")),
                 _e(g["milestones"].get("net_10k_usd_month"))))
    p.append("<div class=\"card\" style=\"margin-top:14px;padding:10px\">%s</div>" % _growth_svg(g["trajectory"]))
    p.append("<p class=\"note\">Monthly net proceeds, month 1 to month %d, from the illustrative assumptions above.</p>"
             % a["months"])
    p.append("<div class=\"keep\"><h3 style=\"margin-top:18px\">Trajectory (selected months)</h3>")
    p.append("<div class=\"card scroll\"><table class=\"zebra\"><thead><tr><th>Month</th>"
             "<th>New buyers</th><th>Units</th><th>Gross USD</th><th>Net USD</th>"
             "<th>Cumulative net USD</th></tr></thead><tbody>")
    for row in g["trajectory"]:
        if row["month"] in (1, 6, 12, 18, 24, 30, 36) or row["month"] == a["months"]:
            p.append("<tr><td class=\"num\">%d</td><td class=\"num\">%s</td><td class=\"num\">%s</td>"
                     "<td class=\"num\">%s</td><td class=\"num\">%s</td><td class=\"num\">%s</td></tr>" % (
                         row["month"], format(float(row["new_buyers"]), ",.2f"),
                         format(float(row["units"]), ",.2f"),                         format(float(row["gross_usd"]), ",.2f"),
                         format(float(row["net_usd"]), ",.2f"),
                         format(float(row["cumulative_net_usd"]), ",.2f")))

    p.append("</tbody></table></div></div>")

    # scenarios
    p.append("<h3 style=\"margin-top:18px\">Scenarios (declared assumption sets)</h3>")
    p.append("<p class=\"sub\">%s</p>" % _e(scen["definitions"]))
    p.append("<div class=\"card scroll\"><table class=\"zebra\"><thead><tr><th>Scenario</th>"
             "<th>New buyers/mo</th><th>Growth/mo</th><th>Panels/buyer</th><th>Buyers month %d</th>"
             "<th>Net, cumulative</th><th>Annualised growth</th></tr></thead><tbody>"
             % int(scen["months"]))
    for s in scen["scenarios"]:
        p.append("<tr><td><b>%s</b></td><td class=\"num\">%s</td><td class=\"num\">%.2f%%</td>"
                 "<td class=\"num\">%s</td><td class=\"num\">%s</td><td class=\"num\">$%s</td>"
                 "<td class=\"num\">%s</td></tr>" % (
                     _e(s["scenario"]), _e(s["new_buyers_month"]),
                     100.0 * float(s["new_buyers_growth_monthly"]), _e(s["panels_per_buyer"]),
                     format(float(s["buyers_end"]), ",.2f"),
                     format(float(s["net_proceeds_end_usd"]), ",.2f"),
                     ("{:.2%}".format(s["cagr_annual"]) if s["cagr_annual"] is not None else "None")))
    p.append("</tbody></table></div>")

    # sensitivity
    p.append("<h3 style=\"margin-top:18px\">What moves month-36 net (one-at-a-time swing)</h3>")
    p.append("<p class=\"sub\">%s</p>" % _e(sens["note"]))
    p.append("<div class=\"card scroll\"><table class=\"zebra\"><thead><tr><th>Parameter</th>"
             "<th>Low</th><th>High</th><th>Net at low</th><th>Net at high</th><th>Swing</th>"
             "<th>Share of max swing</th></tr></thead><tbody>")
    for r in sens["rows"]:
        share = r["share_of_max_swing"] if r["share_of_max_swing"] is not None else 0.0
        p.append("<tr><td><code>%s</code></td><td class=\"num\">%s</td><td class=\"num\">%s</td>"
                 "<td class=\"num\">$%s</td><td class=\"num\">$%s</td><td class=\"num\">$%s</td>"
                 "<td class=\"num\">%.0f%%<div class=\"bar\"><b style=\"width:%.0f%%\"></b></div>"
                 "</td></tr>" % (
                     _e(r["parameter"]), _e(r["low"]), _e(r["high"]),
                     format(float(r["net_end_at_low_usd"]), ",.2f"),
                     format(float(r["net_end_at_high_usd"]), ",.2f"),
                     format(float(r["swing_usd"]), ",.2f"), 100.0 * share, 100.0 * share))
    p.append("</tbody></table></div>")
    p.append("<p class=\"note\">Growth needed to reach <b>$50,000</b> cumulative net by month 36: "
             "<b>%s</b> per month in new buyers against the base %s (declared search bound "
             "100%%/month; reachable: %s). Source: <code>robust.required_growth</code>.</p>" % (
                 ("{:.2%}".format(greq["growth_needed"]) if greq.get("growth_needed") is not None else "None"),
                 "{:.2%}".format(a["new_buyers_growth_monthly"]), _e(greq["reachable"])))
    p.append("</section>")

    p.append("<footer><div class=\"wrap\">Generated from <code>src/mql5bots/gtm</code> "
             "(rank_icps, robust.rank_robustness, parallel_vs_serial, robust.capacity_plan, "
             "allocate.desk_plan, channels.coverage, growth.project, robust.scenarios/sensitivity/required_growth) - rebuild with "
             "<code>python3 -m mql5bots.gtm.cli page --out dist/ICP_ATTRACTION.html "
             "--pdf dist/ICP_ATTRACTION.pdf</code>. "
             "Offline: no external scripts, fonts or images. Planning arithmetic only; no "
             "performance claim is made for any product.</div></footer>")
    p.append("</body></html>")
    return "\n".join(p)


_CHROME_CANDIDATES = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
)


def find_chrome() -> str:
    """Return a local Chrome/Chromium binary usable for headless printing."""
    for name in ("google-chrome", "chromium", "chromium-browser", "chrome"):
        path = shutil.which(name)
        if path:
            return path
    for path in _CHROME_CANDIDATES:
        if os.path.exists(path):
            return path
    raise RuntimeError("Chrome/Chromium not found - open the HTML page and print to PDF manually")


def render_pdf(html_path: str, pdf_path: str, chrome: str = None) -> Dict[str, Any]:
    """Print the self-contained HTML page to a vector PDF with headless Chrome.

    The page carries its own @page rule (A4 landscape) and print styles, so the
    PDF matches the browser view: selectable text, vector chart, no network.
    """
    html_abs = os.path.abspath(html_path)
    pdf_abs = os.path.abspath(pdf_path)
    binary = chrome or find_chrome()
    parent = os.path.dirname(pdf_abs)
    if parent:
        os.makedirs(parent, exist_ok=True)
    fd, tmp_pdf = tempfile.mkstemp(prefix="icp_page_", suffix=".pdf")
    os.close(fd)
    profile = tempfile.mkdtemp(prefix="icp_page_chrome_")
    try:
        proc = subprocess.run(
            [binary, "--headless=new", "--disable-gpu", "--no-first-run",
             "--user-data-dir=" + profile, "--no-pdf-header-footer",
             "--print-to-pdf=" + tmp_pdf, "file://" + html_abs],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180,
        )
        ok = os.path.exists(tmp_pdf) and os.path.getsize(tmp_pdf) > 1000
        head = b""
        if ok:
            with open(tmp_pdf, "rb") as fh:
                head = fh.read(5)
        if not ok or head != b"%PDF-":
            tail = (proc.stdout or b"").decode("utf-8", "replace")[-400:]
            raise RuntimeError("headless Chrome produced no PDF: %s" % tail)
        os.replace(tmp_pdf, pdf_abs)
        os.chmod(pdf_abs, 0o644)
    finally:
        if os.path.exists(tmp_pdf):
            os.unlink(tmp_pdf)
        shutil.rmtree(profile, ignore_errors=True)
    return {"pdf": pdf_abs, "bytes": os.path.getsize(pdf_abs), "source": html_abs}
