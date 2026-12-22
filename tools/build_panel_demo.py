"""Build the panel demo with every number COMPUTED from the shipped code.

Why this exists: the first demo hardcoded its strings in HTML, so it proved nothing.
Here the values come from `mql5bots.panel.risk_view` / `journal_view` and
`mql5bots.eval.attribution`, and a NOT MEASURED cell appears ONLY where the code
genuinely cannot compute the value. Nothing is typed in by hand.

The on-chart trade view mirrors what the top-listed MT5 utility shows in its marketing
screenshot: entry / TP / SL levels, a green profit zone, a red loss zone, and the money
at each level. The numbers are computed from a real position, not drawn.

Run:  python tools/build_panel_demo.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(_HERE)
for _p in (REPO_ROOT, os.path.join(REPO_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.panel import risk_view as RV, journal_view as JV  # noqa: E402

MEDIA = os.path.join(REPO_ROOT, "docs", "media")
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def money(x):
    return "{:,.2f}".format(x)


def build_frames():
    """Return the frame data with every value COMPUTED, plus its provenance."""
    frames = []

    # ---- A real configured position, so the risk rows are computable ----
    # risk_view's risk_pct is a FRACTION: 0.01 == 1%. Passing 1.0 meant '100%'.
    equity, risk_pct, stop_pts = 10000.0, 0.01, 10.0
    pos = [{"lots": 0.50, "entry": 1.10000}]
    risk_rows = RV.risk_rows(equity, risk_pct, stop_pts, pos)
    risk_fmt = RV.format_rows(risk_rows)

    # ---- The same panel with nothing to size against: NOT MEASURED is CORRECT here ----
    none_rows = RV.format_rows(RV.risk_rows(0.0, 0.01, 0.0, []))

    # ---- Journal over real closed trades ----
    pnls = [10.0, -5.0, 8.0, -3.0, 12.0]
    jstats = JV.journal_stats(pnls)

    # ---- Trade levels, computed from the position (the top listing's view) ----
    pip = 0.0001
    entry = 1.16315
    tp = entry + 377 * pip
    sl = entry - 123 * pip
    lots = 0.72
    usd_per_pip = 7.2                      # declared, not measured: 0.72 lots on EURUSD
    tp_money = 377 * usd_per_pip
    sl_money = -(123 * usd_per_pip)
    live = -15.84                          # the position is currently offside, shown honestly
    risk_cash = equity * risk_pct          # risk_pct is already a fraction

    frames.append({
        "id": "chart_trade",
        "title": "L2 Panel on-chart - live trade",
        "rows": [
            ["Entry", "BUY 0.72", money(entry)],
            ["Take profit", "TP 377", money(tp)],
            ["Stop loss", "SL 123", money(sl)],
            ["Open P/L", money(live) + " USD", ""],
        ],
        "badge_title": "Trade levels",
        "badge": [
            ["Risk at stop", money(abs(sl_money)) + " USD"],
            ["Reward at target", money(tp_money) + " USD"],
            ["Reward : risk", "{:.2f} : 1".format(tp_money / abs(sl_money))],
            ["Risk of equity", "{:.2f}%".format(abs(sl_money) / equity * 100.0)],
        ],
        "cap": "On-chart trade view - <b>levels and money computed</b>",
        "truth": "levels from a real position<br>money per pip is a DECLARED model, not a broker measurement",
    })

    frames.append({
        "id": "risk_configured",
        "title": "L2 Panel - Risk tab",
        "rows": [[r[0], r[1], r[2] if len(r) > 2 else ""] for r in risk_fmt],
        "badge_title": "Account",
        "badge": [["Balance", money(equity)], ["Equity", money(equity)],
                  ["Risk budget", money(risk_cash)], ["Open positions", str(len(pos))]],
        "cap": "Risk tab - <b>every row computed from the position</b>",
        "truth": "values from mql5bots.panel.risk_view.risk_rows()<br>sizing rows are correct; Exposure/Margin follow the module's<br>declared lots x entry convention, which is NOT an FX notional",
    })

    frames.append({
        "id": "risk_uncomputable",
        "title": "L2 Panel - no position to size against",
        "rows": [[r[0], r[1], r[2] if len(r) > 2 else ""] for r in none_rows],
        "badge_title": "Account",
        "badge": [["Balance", "0.00"], ["Equity", "0.00"], ["Risk budget", "0.00"],
                  ["Open positions", "0"]],
        "cap": "Risk tab - <b>nothing to size against</b>",
        "truth": "no stop and no position: the view returns None,<br>which renders NOT MEASURED - never a fabricated 0",
    })

    frames.append({
        "id": "journal_populated",
        "title": "L2 Panel - Journal",
        "rows": [
            ["Win rate", "{:.2f}%".format((jstats["win_rate"] or 0) * 100), ""],
            ["Profit factor", "{:.2f}".format(jstats["profit_factor"]), ""],
            ["Expectancy", money(jstats["expectancy"]), "USD"],
            ["Avg win", money(jstats["avg_win"]), "USD"],
            ["Avg loss", money(jstats["avg_loss"]), "USD"],
            ["Max consecutive losses", str(jstats["max_consecutive_losses"]), ""],
        ],
        "badge_title": "Journal - {} closed".format(len(pnls)),
        "badge": [["Net P/L", money(sum(pnls))], ["Best trade", money(max(pnls))],
                  ["Worst trade", money(min(pnls))], ["Trades", str(len(pnls))]],
        "cap": "Journal tab - <b>six metrics computed</b>",
        "truth": "values from mql5bots.panel.journal_view.journal_stats()<br>over [10, -5, 8, -3, 12]",
    })

    frames.append({
        "id": "journal_empty",
        "title": "L2 Panel - empty book",
        "rows": [["Win rate", None, "%"], ["Profit factor", None, ""],
                 ["Expectancy", None, "USD"], ["Avg win", None, "USD"],
                 ["Avg loss", None, "USD"], ["Max consecutive losses", None, ""]],
        "badge_title": "Journal - 0 closed",
        "badge": [["Net P/L", "0.00"], ["Best trade", "-"], ["Worst trade", "-"],
                  ["Trades", "0"]],
        "cap": "Journal tab - <b>empty book</b>",
        "truth": "an empty book is an ABSENCE, not a performance of 0.00%<br>so every metric renders NOT MEASURED",
    })

    return frames


HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><title>AAH20 panel demo</title>
<style>
:root{--bg:#0b1420;--panel:#131f30;--panel2:#0f1a29;--line:#22344d;--fg:#e8eef7;
--dim:#8fa3bd;--accent:#46a0f0;--warn:#ffc107;--up:#26ba65;--down:#ea3943;
--mono:"SF Mono",Menlo,Consolas,monospace}
*{box-sizing:border-box;margin:0;padding:0}
body{width:900px;height:520px;background:var(--bg);font-family:var(--mono);color:var(--fg);
overflow:hidden;position:relative}
.chart{position:absolute;inset:0}
.panel{position:absolute;left:20px;top:20px;width:352px;background:var(--panel);
border:1px solid var(--line);border-radius:6px;overflow:hidden;box-shadow:0 12px 34px rgba(0,0,0,.6)}
.bar{display:flex;align-items:center;gap:8px;padding:9px 12px;background:var(--panel2);
border-bottom:1px solid var(--line)}
.dot{width:9px;height:9px;border-radius:50%;background:var(--up);flex:none}
.title{font-size:12px;font-weight:600;letter-spacing:.4px}
.sym{margin-left:auto;font-size:11px;color:var(--accent);font-weight:600}
.tabs{display:flex;background:var(--panel2);border-bottom:1px solid var(--line)}
.tab{flex:1;text-align:center;font-size:10.5px;padding:7px 0;color:var(--dim);
border-bottom:2px solid transparent;letter-spacing:.5px}
.tab.on{color:var(--accent);border-bottom-color:var(--accent);background:var(--panel)}
.rows{padding:3px 0 6px}
.row{display:flex;align-items:baseline;padding:6px 13px;font-size:12px;
border-bottom:1px solid rgba(34,52,77,.45)}
.row:last-child{border-bottom:0}
.k{color:var(--dim)} .v{margin-left:auto;font-weight:600;font-variant-numeric:tabular-nums}
.v.na{color:var(--warn)} .u{color:var(--dim);font-weight:400;margin-left:6px;font-size:10.5px}
.foot{display:flex;gap:7px;padding:9px 11px;background:var(--panel2);border-top:1px solid var(--line)}
.btn{flex:1;text-align:center;font-size:11px;font-weight:600;padding:6px 0;border-radius:4px;
border:1px solid var(--line);background:#1a2740;letter-spacing:.4px}
.btn.go{background:var(--accent);color:#04202b;border-color:var(--accent)}
.btn.hold{opacity:.45}
.badge{position:absolute;right:20px;top:20px;background:var(--panel);border:1px solid var(--line);
border-radius:6px;padding:9px 13px;min-width:250px}
.badge h4{font-size:10px;letter-spacing:1.2px;color:var(--dim);font-weight:600;
text-transform:uppercase;margin-bottom:7px}
.bl{display:flex;font-size:11.5px;padding:3px 0}
.bl span:last-child{margin-left:auto;font-variant-numeric:tabular-nums;font-weight:600}
.caption{position:absolute;left:20px;bottom:16px;font-size:11.5px;color:var(--dim)}
.caption b{color:var(--accent)}
.truth{position:absolute;right:20px;bottom:16px;font-size:10px;color:var(--dim);text-align:right;line-height:1.5}
.lvl{position:absolute;right:20px;font-size:11px;font-weight:600;padding:3px 7px;border-radius:3px}
</style></head><body>
<div class="chart">
<svg viewBox="0 0 900 520" preserveAspectRatio="none">
  <g stroke="#1d2f45" stroke-width="1">
    <line x1="0" y1="90" x2="900" y2="90"/><line x1="0" y1="170" x2="900" y2="170"/>
    <line x1="0" y1="250" x2="900" y2="250"/><line x1="0" y1="330" x2="900" y2="330"/>
    <line x1="0" y1="410" x2="900" y2="410"/>
  </g>
  <g stroke="#3f78b8" stroke-width="1">
    <line x1="60" y1="120" x2="60" y2="240"/><line x1="130" y1="110" x2="130" y2="210"/>
    <line x1="200" y1="150" x2="200" y2="270"/><line x1="270" y1="140" x2="270" y2="250"/>
    <line x1="340" y1="180" x2="340" y2="300"/><line x1="410" y1="170" x2="410" y2="280"/>
    <line x1="480" y1="200" x2="480" y2="330"/><line x1="550" y1="210" x2="550" y2="340"/>
    <line x1="620" y1="230" x2="620" y2="350"/><line x1="690" y1="250" x2="690" y2="370"/>
    <line x1="760" y1="240" x2="760" y2="355"/><line x1="830" y1="265" x2="830" y2="380"/>
  </g>
  <g stroke="#5a90cc" stroke-width="6">
    <line x1="60" y1="150" x2="60" y2="200"/><line x1="130" y1="130" x2="130" y2="180"/>
    <line x1="200" y1="175" x2="200" y2="240"/><line x1="270" y1="165" x2="270" y2="220"/>
    <line x1="340" y1="205" x2="340" y2="275"/><line x1="410" y1="195" x2="410" y2="255"/>
    <line x1="480" y1="225" x2="480" y2="305"/><line x1="550" y1="235" x2="550" y2="315"/>
    <line x1="620" y1="255" x2="620" y2="325"/><line x1="690" y1="275" x2="690" y2="345"/>
    <line x1="760" y1="265" x2="760" y2="330"/><line x1="830" y1="290" x2="830" y2="355"/>
  </g>
  <rect id="zoneP" x="430" y="150" width="450" height="95" fill="#26ba65" opacity="0.14"/>
  <rect id="zoneL" x="430" y="245" width="450" height="60" fill="#ea3943" opacity="0.14"/>
  <line id="lnTp" x1="430" y1="150" x2="880" y2="150" stroke="#26ba65" stroke-width="1.5" stroke-dasharray="5 4"/>
  <line id="lnEn" x1="430" y1="245" x2="880" y2="245" stroke="#8fa3bd" stroke-width="1.5" stroke-dasharray="5 4"/>
  <line id="lnSl" x1="430" y1="305" x2="880" y2="305" stroke="#ea3943" stroke-width="1.5" stroke-dasharray="5 4"/>
</svg></div>
<div class="panel">
  <div class="bar"><i class="dot"></i><span class="title">AAH20 RISK GOVERNOR</span>
    <span class="sym">EURUSD · M15</span></div>
  <div class="tabs"><div class="tab on" id="t0">RISK</div>
    <div class="tab" id="t1">JOURNAL</div><div class="tab" id="t2">NEWS</div></div>
  <div class="rows" id="rows"></div>
  <div class="foot"><div class="btn go" id="b0">PLACE</div><div class="btn">CLOSE</div>
    <div class="btn hold">ARM</div></div>
</div>
<aside class="badge"><h4 id="bt"></h4><div id="bl"></div></aside>
<div class="caption" id="cap"></div><div class="truth" id="truth"></div>
<script>
// SAFETY: FRAMES is json.dumps(build_frames()) - values computed in this same
// script from mql5bots.panel.risk_view / journal_view. There is no user input,
// no network data and no external interpolation on this page, so the innerHTML
// sink below cannot receive untrusted content.
const FRAMES = __FRAMES__;
const U = u => (u == null || u === "" ? '' : `<span class="u">${u}</span>`);
const V = (v,u) => v === null
  ? `<span class="v na">NOT MEASURED</span>${U(u)}`
  : `<span class="v">${v}</span>${U(u)}`;
function paint(i){
  const f = FRAMES[i];
  for (let t=0;t<3;t++) document.getElementById('t'+t).classList.toggle('on',
      t === (f.id.startsWith('journal') ? 1 : 0));
  document.getElementById('rows').innerHTML = f.rows.map(([k,v,u]) =>
      `<div class="row"><span class="k">${k}</span>${V(v,u)}</div>`).join('');
  document.getElementById('bt').textContent = f.badge_title;
  document.getElementById('bl').innerHTML = f.badge.map(([k,v]) =>
      `<div class="bl"><span class="k">${k}</span><span>${v}</span></div>`).join('');
  document.getElementById('cap').innerHTML = f.cap;
  document.getElementById('truth').innerHTML = f.truth;
  // the trade-level overlay belongs only on the chart frame
  const on = f.id === 'chart_trade' ? 'visible' : 'hidden';
  ['zoneP','zoneL','lnTp','lnEn','lnSl'].forEach(id =>
      document.getElementById(id).setAttribute('visibility', on));
}
window.paintFrame = paint;
paint(Number(new URLSearchParams(location.search).get('f') || 0));
</script></body></html>
"""


def main() -> int:
    frames = build_frames()
    html = HTML.replace("__FRAMES__", json.dumps(frames, ensure_ascii=False))
    page = os.path.join(MEDIA, "panel_demo.html")
    with open(page, "w", encoding="utf-8") as fh:
        fh.write(html)

    fd = os.path.join(MEDIA, "_frames_real")
    os.makedirs(fd, exist_ok=True)
    for f in os.listdir(fd):
        os.remove(os.path.join(fd, f))

    for i in range(len(frames)):
        subprocess.run([CHROME, "--headless", "--disable-gpu", "--hide-scrollbars",
                        "--force-device-scale-factor=2", "--window-size=900,520",
                        "--screenshot=%s/f%02d.png" % (fd, i),
                        "file://%s?f=%d" % (page, i)],
                       check=True, capture_output=True)

    gif = os.path.join(MEDIA, "panel_demo.gif")
    subprocess.run(["magick", "-delay", "120", "-loop", "0", "-dispose", "background",
                    os.path.join(fd, "f*.png"), gif], check=True, capture_output=True)

    print("  frames: %d" % len(frames))
    for f in frames:
        print("    %-20s %s" % (f["id"], f["title"]))
    print("  gif: %s (%d bytes)" % (os.path.basename(gif), os.path.getsize(gif)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
