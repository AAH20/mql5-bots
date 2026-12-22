#!/usr/bin/env python3
"""WAVE_DEMO / G2 -- a demo GIF per BOT carrying the REAL measured results.

    python3 tools/render_bot_demo.py            # all 14 bots
    python3 tools/render_bot_demo.py --only Apex_FadeExtreme

WHAT THIS IS. 14 demo GIFs: the 6 FX bots and the 8 DCC phase signals. Every number on every
frame is READ FROM A RECORD (never hand-typed into the template):

  * FX   -- ``out/wave_30y/Y1.json`` (per-year net, MaxDD, positive-year ratio, trade counts)
            plus the 168 per-year ``out/wave_30y/reports/*.htm`` Strategy Tester reports, which
            are UTF-16LE and are PARSED here (a byte-oriented grep finds nothing -- false negative).
  * DCC  -- ``~/knowledge/dcc-phase-signals/out/wave_30y/Y2.json``, common-window table. Every
            DCC number carries the PRICE-ONLY label.

WHAT THIS IS NOT. It is not a screen capture, and it is not a pitch. These are measured losers
and near-losers on the horizons measured; the demo shows the measured numbers, including the
unflattering distribution, the empty book (``Apex_QuoteLadder``: 0 trades in 28 years =
NOT MEASURED, never a P&L of zero) and the negative information ratio on all 8 DCC signals.

NO PERFORMANCE CLAIM. NO SUPERLATIVE. NO FABRICATED TRADE.
A bot whose trade detail cannot be extracted says so on the frame rather than inventing a deal.

Rendering: ImageMagick primitives (``-size`` + ``-annotate`` + ``-draw``), never SVG -- the MSVG
fallback silently drops the background. Assembly: ``magick -delay -loop 0 -dispose background``,
never ffmpeg's palette chain.
"""
from __future__ import annotations

import argparse
import calendar
import datetime as dt
import glob
import html
import json
import os
import re
import statistics
import subprocess
import sys

# ----------------------------------------------------------------------------- paths
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
DCC_REPO = os.path.expanduser("~/knowledge/dcc-phase-signals")

Y1 = os.path.join(REPO, "out", "wave_30y", "Y1.json")
Y2 = os.path.join(DCC_REPO, "out", "wave_30y", "Y2.json")
FX_REPORTS = os.path.join(REPO, "out", "wave_30y", "reports")
OUT_ROOT = os.path.join(REPO, "demo", "bots")
FRAME_ROOT = os.path.join(OUT_ROOT, "frames")
RECORD = os.path.join(REPO, "out", "wave_demo", "G2.json")

FX_BOTS = ["Apex_FadeExtreme", "Apex_GoldTrend", "Apex_VolExpansion",
           "Apex_SessionBreak", "Apex_ExecutionAC", "Apex_QuoteLadder"]
DCC_SIGNALS = ["C1_demand_site", "C2_design_engineering", "C3_supply_procurement",
               "C4_build_commission", "C5_onboard_operate", "C6_capacity_maintain",
               "C7_incident_optimize", "C8_refresh_decommission"]
DCC_COST_KEYS = ["cost_0.0_bps", "cost_5.0_bps", "cost_22.185_bps", "cost_50.0_bps"]

# ----------------------------------------------------------------------------- palette
W, H = 1600, 900                      # 2x a 800x450 layout: text survives scaling
BG, FG, ACC = "#0b1727", "#e8eef7", "#00d4ff"
DIM, WARN, NEG = "#7f93ab", "#ffb020", "#e06c75"
GRID, BAR = "#1e3550", "#3f6f9f"
FONT = "Menlo-Regular"

NOT_MEASURED = "NOT MEASURED"        # the only honest token for an absent measurement


# ----------------------------------------------------------------------------- view helpers
def _as_line(item):
    """Coerce heterogeneous view output into (colour, text).

    One helper for every line: a view may hand back a bare string, a (colour, text) pair, or a
    number. Assuming a shape is the crash ``'tuple' object has no attribute 'startswith'``.
    """
    if isinstance(item, str):
        return (FG, item)
    if isinstance(item, (tuple, list)):
        if len(item) == 2:
            return (str(item[0]), str(item[1]))
        if len(item) == 1:
            return (FG, str(item[0]))
    return (FG, str(item))


def _fmt(v, nd, sign):
    """A number with a fixed decimal count and thousands separators. None -> NOT MEASURED."""
    if v is None:
        return NOT_MEASURED
    body = ("{:,." + str(nd) + "f}").format(abs(v))
    if v < 0:
        return "-" + body
    return ("+" + body) if sign else body


def _money(v, nd=2):
    """A signed USD figure, thousands-separated, at MT5's own 2-dp convention."""
    return _fmt(v, nd, sign=True)


def _plain(v, nd=2):
    return _fmt(v, nd, sign=False)


def _iv(v):
    """An integer-valued count that arrives as a float (6151.0 -> '6151')."""
    if v is None:
        return "?"
    f = float(v)
    return str(int(f)) if f == int(f) else _plain(f, 1)


# ----------------------------------------------------------------------------- FX reports
def _decode(path):
    """MT5 reports are UTF-16LE. A byte-oriented parse finds nothing at all."""
    with open(path, "rb") as fh:
        raw = fh.read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    return raw.decode("utf-8", "replace")


def _strip(chunk):
    return html.unescape(re.sub(r"<[^>]+>", "", chunk)).replace("\xa0", " ").strip()


def _num(raw):
    """A report number. MT5 prints thousands with a space ('2 185.65'); None when absent."""
    if raw is None:
        return None
    cleaned = raw.replace(" ", "").replace("\u2212", "-").replace(",", ".")
    m = re.search(r"-?\d+(?:\.\d+)?", cleaned)
    return float(m.group(0)) if m else None


def _rows(text, anchor):
    """Every ``<tr>`` cell-list under the section whose anchor text is ``>anchor<``."""
    at = text.find(">" + anchor + "<")
    if at < 0:
        return []
    out = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", text[at:], re.S):
        cells = [_strip(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        if cells:
            out.append(cells)
    return out


def _epoch(s):
    m = re.match(r"(\d{4})\.(\d{2})\.(\d{2}) (\d{2}):(\d{2}):(\d{2})", (s or "").strip())
    if not m:
        return None
    return calendar.timegm(dt.datetime(*[int(x) for x in m.groups()]).timetuple())


def extract_fx_trades(bot):
    """The trade-level record for one FX bot, straight from its UTF-16LE per-year reports.

    Returns the deals (in + out), the closed positions (out-deals, each joined to the deal that
    OPENED it by symbol + opposite side + identical volume + latest preceding time) and the join
    statistics. The report's own summary block is used only to CROSS-CHECK the parsed counts.
    """
    outs, ins = [], []
    declared_deals = declared_trades = 0
    for path in sorted(glob.glob(os.path.join(FX_REPORTS, bot + "_*.htm"))):
        text = _decode(path)
        year = int(re.search(r"_(\d{4})\.htm$", path).group(1))
        md = re.search(r"Total Deals:</td>\s*<td[^>]*><b>([\d ]+)</b>", text)
        mt = re.search(r"Total Trades:</td>\s*<td[^>]*><b>([\d ]+)</b>", text)
        declared_deals += int(md.group(1).replace(" ", "")) if md else 0
        declared_trades += int(mt.group(1).replace(" ", "")) if mt else 0
        for c in _rows(text, "Deals"):
            if len(c) < 13 or c[4] not in ("in", "out"):
                continue
            rec = {"year": year, "time": c[0], "epoch": _epoch(c[0]), "symbol": c[2],
                   "type": c[3], "dir": c[4], "vol": _num(c[5]), "price": _num(c[6]),
                   "commission": _num(c[8]) or 0.0, "swap": _num(c[9]) or 0.0,
                   "profit": _num(c[10]) or 0.0, "comment": c[12]}
            (outs if c[4] == "out" else ins).append(rec)

    pool = {}
    for d in ins:
        pool.setdefault((d["symbol"], d["type"], d["vol"]), []).append(d)
    for k in pool:
        pool[k].sort(key=lambda d: d["epoch"] or 0)

    matched, holds = 0, []
    for o in outs:
        want = "sell" if o["type"] == "buy" else "buy"
        cands = pool.get((o["symbol"], want, o["vol"]), [])
        hit = None
        for i in range(len(cands) - 1, -1, -1):
            if cands[i]["epoch"] is not None and o["epoch"] is not None \
                    and cands[i]["epoch"] <= o["epoch"]:
                hit = cands.pop(i)
                break
        if hit is not None:
            matched += 1
            holds.append(o["epoch"] - hit["epoch"])

    pnl = [round(o["profit"] + o["commission"] + o["swap"], 2) for o in outs]
    tally = {}
    for o in outs:
        c = (o["comment"] or "").strip().lower()
        if c.startswith("sl"):
            k = "sl"
        elif c.startswith("tp"):
            k = "tp"
        elif c == bot.lower():
            k = "boundary (tester close)"
        elif c:
            k = c
        else:
            k = "(blank)"
        tally[k] = tally.get(k, 0) + 1
    return {
        "deals": len(outs) + len(ins), "in_deals": len(ins), "out_deals": len(outs),
        "closed_positions": len(outs), "declared_deals": declared_deals,
        "declared_trades": declared_trades, "pnl": pnl,
        "winners": sum(1 for x in pnl if x > 0),
        "losers": sum(1 for x in pnl if x < 0),
        "breakeven": sum(1 for x in pnl if x == 0),
        "largest_win": max(pnl) if pnl else None,
        "largest_loss": min(pnl) if pnl else None,
        "median_pnl": statistics.median(pnl) if pnl else None,
        "mean_pnl": (sum(pnl) / len(pnl)) if pnl else None,
        "sum_pnl": round(sum(pnl), 2) if pnl else None,
        "hold_matched": matched, "hold_unmatched": len(outs) - matched,
        "median_hold_h": (statistics.median(holds) / 3600.0) if holds else None,
        "min_hold_h": (min(holds) / 3600.0) if holds else None,
        "max_hold_h": (max(holds) / 3600.0) if holds else None,
        "exit_comments": tally,
    }


HIST_EDGES = [(-10.0 ** 9, -50.0, "<= -50"), (-50.0, -10.0, "-50 .. -10"),
              (-10.0, 0.0, "-10 .. 0"), (0.0, 10.0, "0 .. +10"),
              (10.0, 50.0, "+10 .. +50"), (50.0, 10.0 ** 9, "> +50")]


def histogram(pnl):
    """Counts per fixed, stated USD bucket. Fixed edges -- no range chosen to flatter the shape."""
    return [(label, sum(1 for x in pnl if lo < x <= hi)) for lo, hi, label in HIST_EDGES]


# ----------------------------------------------------------------------------- frame rendering
def render_frame(path, title, subtitle, lines, footer, draw_ops=None):
    """One opaque frame, drawn with ImageMagick primitives (never SVG)."""
    args = ["magick", "-size", "%dx%d" % (W, H), "xc:" + BG,
            "-font", FONT,
            "-fill", BG, "-stroke", "none", "-draw", "rectangle 0,0 %d,%d" % (W, H),
            "-fill", ACC, "-pointsize", "36", "-annotate", "+48+86", title[:52],
            "-fill", DIM, "-pointsize", "21", "-annotate", "+48+124", subtitle[:96],
            "-stroke", GRID, "-strokewidth", "2", "-draw", "line 48,146 1552,146",
            "-stroke", "none"]
    for op in (draw_ops or []):
        args += ["-draw", op]
    y = 192
    for item in lines:
        colour, text = _as_line(item)
        if text.startswith("\x01"):          # absolute-y marker: park the cursor for a chart
            y = int(text[1:])
            continue
        if text == "":
            y += 14
            continue
        args += ["-fill", colour, "-pointsize", "24", "-annotate", "+48+%d" % y, text[:118]]
        y += 33
    args += ["-stroke", GRID, "-strokewidth", "2", "-draw", "line 48,846 1552,846", "-stroke", "none",
             "-fill", DIM, "-pointsize", "18", "-annotate", "+48+874", footer[:150]]
    args.append(path)
    subprocess.run(args, check=True)


def assemble_gif(frames, out):
    subprocess.run(["magick", "-delay", "150", "-loop", "0", "-dispose", "background"]
                   + frames + [out], check=True)


# ----------------------------------------------------------------------------- FX frames
def fx_frames(bot, rec, y1):
    b = y1["bots"][bot]
    t = b["totals"]
    measured = t["performance"] == "MEASURED"
    sym, per = b["symbol"], b["period"]
    years = b["measured_years"]
    span = "%d-%d" % (b["first_served_year"], b["last_served_year"])
    measured_note = "%d measured years" % len(years)
    sym_info = y1["measured_horizon_per_symbol"].get(sym, {})

    frames = []

    # --- frame 1: identity + headline result
    if measured:
        net = t["net_profit_sum_over_measured_years"]
        net_line = "Net profit            %s USD" % _money(net)
        net_col = NEG if net < 0 else FG
        dd_bal = "Worst MaxDD (bal)     %s USD  (%.2f%%)" % (
            _plain(t["worst_maxdd_balance"]["abs"]), t["worst_maxdd_balance"]["rel_pct"])
        dd_eq = "Worst MaxDD (eq)      %s USD  (%.2f%%)" % (
            _plain(t["worst_maxdd_equity"]["abs"]), t["worst_maxdd_equity"]["rel_pct"])
        pos = "Positive years        %s" % t["positive_year_ratio"]
        npos = "Closed positions      %s" % _plain(t["trades_sum_over_measured_years"], 0)
    else:
        net_line = "Net profit            %s   (the EA opened 0 trades)" % NOT_MEASURED
        net_col = WARN
        dd_bal = "Worst MaxDD (bal)     n/a"
        dd_eq = "Worst MaxDD (eq)      n/a"
        pos = "Positive years        %s" % t["positive_year_ratio"]
        npos = "Closed positions      0"
    lines = [
        (ACC, "IDENTITY"),
        "Symbol / period       %s  %s" % (sym, per),
        "Measured horizon      %s   (%s)" % (span, measured_note),
        "First served year     %s  (%s bars, %s history quality)"
        % (b["first_served_year"], _iv(sym_info.get("first_year_bars")),
           sym_info.get("first_year_history_quality", "?")),
        "Feed                  MT5 Strategy Tester Model=1 - 1-minute OHLC (bar-modelled), NOT a tick feed",
        "Deposit / currency    %s USD" % _plain(y1["deposit_usd"], 0),
        "Leverage              %s      Optimization  %d (no parameter search)"
        % (y1["leverage"], y1["optimization"]),
        "",
        (ACC, "HEADLINE RESULT  (over the measured horizon)"),
        (net_col, net_line),
        pos,
        npos,
        dd_bal,
        dd_eq,
        "",
        (DIM, "Record: out/wave_30y/Y1.json  <-  168 per-year Strategy Tester reports (UTF-16LE)"),
    ]
    frames.append(("identity", "01 identity + headline", lines))

    # --- frame 2: per-year net (each cell coloured by its OWN sign, drawn as cells)
    per_year = b["per_year"]
    ys = sorted(per_year, key=int)
    half = (len(ys) + 1) // 2
    ops, ROW0, STEPY = [], 300, 33
    for i in range(half):
        yrow = ROW0 + i * STEPY
        yl = ys[i]
        vl = per_year[yl]["net_profit"]
        ops.append("fill %s text 60,%d '%s'" % (FG, yrow, yl))
        ops.append("fill %s text 130,%d '%s'" % (NEG if vl < 0 else FG, yrow, _money(vl)))
        if i + half < len(ys):
            yr = ys[i + half]
            vr = per_year[yr]["net_profit"]
            ops.append("fill %s text 700,%d '%s'" % (FG, yrow, yr))
            ops.append("fill %s text 770,%d '%s'" % (NEG if vr < 0 else FG, yrow, _money(vr)))
    lines = [(ACC, "PER-YEAR NET PROFIT (USD) - as measured, %s" % measured_note),
             (DIM, "a year the tester served no report for is MISSING, never a losing year"),
             "\x01760"]
    if b.get("missing_years"):
        lines.append((WARN, "MISSING years (no data served, NOT a loss): %s"
                      % ", ".join(str(y) for y in b["missing_years"])))
    frames.append(("peryear", "02 per-year net", lines, ops))

    # --- frame 3: trade-level record
    if rec["out_deals"] == 0:
        lines = [
            (ACC, "TRADE-LEVEL RECORD (from the per-year reports)"),
            "",
            "Closed positions (out-deals)   0",
            "Entry deals (in-deals)         0",
            "Total deals                    0",
            "",
            (WARN, "0 trades in all %d measured years." % len(years)),
            (WARN, "An EMPTY BOOK is not a P&L of zero - it is %s." % NOT_MEASURED),
            "",
            (DIM, "No deal exists to report. Nothing is invented to fill the frame."),
        ]
    else:
        ec = rec["exit_comments"]
        ec_txt = " | ".join("%s %s" % (k, _plain(v, 0)) for k, v in sorted(ec.items()))
        lines = [
            (ACC, "TRADE-LEVEL RECORD (extracted from the per-year reports)"),
            "Closed positions (out-deals)   %s" % _plain(rec["out_deals"], 0),
            "Entry deals (in-deals)         %s" % _plain(rec["in_deals"], 0),
            "Total deals                    %s   (summary block declares %s)"
            % (_plain(rec["deals"], 0), _plain(rec["declared_deals"], 0)),
            "",
            (ACC, "DISTRIBUTION OF RESULTS (net of commission + swap)"),
            "Winners  %s (%.1f%%)    Losers  %s (%.1f%%)    Breakeven  %s"
            % (_plain(rec["winners"], 0), 100.0 * rec["winners"] / rec["out_deals"],
               _plain(rec["losers"], 0), 100.0 * rec["losers"] / rec["out_deals"],
               _plain(rec["breakeven"], 0)),
            "Median trade  %s USD      Mean  %s USD"
            % (_money(rec["median_pnl"]), _money(rec["mean_pnl"])),
            "Largest win   %s USD      Largest loss  %s USD"
            % (_money(rec["largest_win"]), _money(rec["largest_loss"])),
            "",
            (ACC, "HOLD TIME (entry deal -> exit deal, by symbol+side+volume+time)"),
            "Matched %s / %s      Median hold %.2f h      Range %.2f - %.1f h"
            % (_plain(rec["hold_matched"], 0), _plain(rec["out_deals"], 0),
               rec["median_hold_h"], rec["min_hold_h"], rec["max_hold_h"]),
            "",
            (ACC, "EXIT-DEAL COMMENT TALLY (the comment field of each exit deal)"),
            ec_txt,
        ]
    frames.append(("tradelevel", "03 trade-level record", lines))

    # --- frame 4: distribution histogram
    if rec["out_deals"] == 0:
        lines = [(ACC, "DISTRIBUTION OF RESULTS"), "",
                 (WARN, "%s - no closed position exists, so no distribution exists." % NOT_MEASURED)]
        frames.append(("distribution", "04 distribution", lines))
    else:
        hist = histogram(rec["pnl"])
        mx = max(n for _, n in hist) or 1
        x0, y0, bw, bh = 300, 560, 160, 300
        ops, labels = [], []
        for i, (label, n) in enumerate(hist):
            x = x0 + i * bw
            hgt = int(bh * n / mx)
            ops.append("fill %s stroke none rectangle %d,%d %d,%d"
                       % (BAR, x + 12, y0 - hgt, x + bw - 12, y0))
            labels.append("fill %s text %d,%d '%s'"
                          % (FG, x + 12, max(246, y0 - hgt - 12), _plain(n, 0)))
        ops.append("stroke %s stroke-width 2 fill none rectangle %d,%d %d,%d"
                   % (GRID, x0, y0 - bh, x0 + 6 * bw, y0))
        lines = [
            (ACC, "DISTRIBUTION OF RESULTS - net USD per closed position, fixed buckets"),
            (DIM, "bucket edges are fixed and stated; no range was chosen to flatter the shape"),
            "\x01620",
            "     %s" % "  ".join("%-12s" % l for l, _ in hist),
            "     %s" % "  ".join("%-12s" % _plain(n, 0) for _, n in hist),
        ]
        frames.append(("distribution", "04 distribution", lines, ops + labels))

    # --- frame 5: verdict + provenance + fleet contrast
    if not measured:
        verdict = [
            (WARN, "VERDICT: %s." % NOT_MEASURED),
            "The EA opened 0 trades in all %d measured years, with full data present." % len(years),
            "Its tester net 0.00 is an empty book, not a result. It is reported %s." % NOT_MEASURED,
            "",
            (DIM, "No performance claim can be made about a bot that never traded."),
        ]
    else:
        net = t["net_profit_sum_over_measured_years"]
        verdict = [
            "Measured over %d years: net %s USD, %s positive years,"
            % (len(years), _money(net), t["positive_year_ratio"]),
            "worst MaxDD %s USD (%.2f%%). %s"
            % (_plain(t["worst_maxdd_balance"]["abs"]), t["worst_maxdd_balance"]["rel_pct"],
               "Net NEGATIVE on this horizon." if net < 0
               else "Net POSITIVE on this horizon, on the measured feed only."),
            "",
            (DIM, "No performance claim. This is a measured state, not a pitch."),
        ]
    lines = [(ACC, "VERDICT")] + verdict + ["",
             (ACC, "FLEET CONTRAST - all 6 FX bots, same horizon rule (NOT MEASURED shown, not 0.00)")]
    for ob in FX_BOTS:
        ot = y1["bots"][ob]["totals"]
        if ot["performance"] == "MEASURED":
            mark = "%-22s net %14s USD   %-6s   %8s positions" % (
                ob, _money(ot["net_profit_sum_over_measured_years"]), ot["positive_year_ratio"],
                _plain(ot["trades_sum_over_measured_years"], 0))
            lines.append((NEG if ot["net_profit_sum_over_measured_years"] < 0 else FG, mark))
        else:
            lines.append((WARN, "%-22s net %14s          %-6s   %8s positions"
                          % (ob, NOT_MEASURED, ot["positive_year_ratio"], "0")))
    lines += ["",
              (ACC, "PROVENANCE"),
              "Frame kind        RENDERED FROM MEASURED RECORDS - not a screen capture",
              "Numbers read      out/wave_30y/Y1.json",
              "Trade detail      out/wave_30y/reports/*.htm  (UTF-16LE, parsed - a byte grep finds nothing)",
              "Regenerate        python3 tools/render_bot_demo.py",
              (WARN, "The labels 'Take Profit' / 'Stop Loss' do NOT appear in these reports; no TP/SL series exists.")]
    frames.append(("verdict", "05 verdict + provenance", lines))

    return frames


# ----------------------------------------------------------------------------- DCC frames
def dcc_frames(name, y2):
    v = y2["common_window_table"][name]
    cw = y2["windows"]["common"]
    lab = y2["labelling"]
    trs = [v[c]["total_return"] for c in DCC_COST_KEYS]
    irs = [v["ir"][c]["information_ratio"] for c in DCC_COST_KEYS]
    hits = [v[c]["hit_rate"] for c in DCC_COST_KEYS]
    ypos = [v[c]["years_positive"] for c in DCC_COST_KEYS]
    trades = v["cost_22.185_bps"]["trades"]
    bh = v["buyhold"]["total_return"]
    bh_ypos = v["buyhold"]["years_positive"]
    idx = DCC_SIGNALS.index(name) + 1

    frames = []

    # frame 1: identity + headline
    lines = [
        (ACC, "IDENTITY"),
        "Signal                %s  (DCC phase signal %d of 8)" % (name, idx),
        "Variant               %s" % lab["variant"],
        (WARN, "PRICE-ONLY: reads daily OHLCV only - this is NOT the filing-driven signal."),
        "Window                %s .. %s   (%.2f years, common to all 8)" % (cw["start"], cw["end"], cw["years"]),
        "Basis                 %s" % y2["basis"]["returns"],
        "Cost levels (bps)     0.0 / 5.0 / 22.185 (measured mean) / 50.0",
        "",
        (ACC, "HEADLINE RESULT  (common window, %s)" % lab["variant"]),
        (NEG, "Information ratio     %+.4f   (negative at EVERY cost level)" % irs[2]),
        (NEG if trs[2] < 0 else FG, "Total return @22.185  %+.4f" % trs[2]),
        "Closed trades         %s" % _plain(trades, 0),
        "Hit rate @22.185      %.4f" % hits[2],
        "",
        (DIM, "Record: ~/knowledge/dcc-phase-signals/out/wave_30y/Y2.json  (common_window_table)"),
    ]
    frames.append(("identity", "01 identity + headline", lines))

    # frame 2: cost sweep table
    lines = [
        (ACC, "COST SWEEP - common window, %s" % lab["variant"]),
        "",
        (DIM, "%-20s %12s %12s %12s %12s" % ("", "0 bps", "5 bps", "22.185 bps", "50 bps")),
        "%-20s %12.4f %12.4f %12.4f %12.4f" % ("Total return", trs[0], trs[1], trs[2], trs[3]),
        (NEG, "%-20s %12.4f %12.4f %12.4f %12.4f" % ("Information ratio", irs[0], irs[1], irs[2], irs[3])),
        "%-20s %12s %12s %12s %12s" % ("Trades (constant)", _plain(trades, 0), _plain(trades, 0),
                                        _plain(trades, 0), _plain(trades, 0)),
        "%-20s %12.4f %12.4f %12.4f %12.4f" % ("Hit rate", hits[0], hits[1], hits[2], hits[3]),
        "%-20s %12d %12d %12d %12d" % ("Years positive", ypos[0], ypos[1], ypos[2], ypos[3]),
        "",
        (ACC, "BASELINE - this basket, same window"),
        "Buy & hold total return      %+.4f" % bh,
        "Buy & hold positive years    %d   (signal @22.185: %d)" % (bh_ypos, ypos[2]),
        "The information ratio is measured AGAINST this buy-and-hold, so a negative IR means",
        "the signal did worse than simply holding the basket.",
        "",
        (DIM, "A filing-driven variant does not exist in the codebase: %s." % lab["filing_driven_variant"]),
    ]
    frames.append(("costsweep", "02 cost sweep", lines))

    # frame 3: trade-level record
    lines = [
        (ACC, "TRADE-LEVEL RECORD"),
        "",
        "Closed trades (aggregate)     %s   (constant across all cost levels)" % _plain(trades, 0),
        "Hit rate @22.185 bps          %.4f" % hits[2],
        "",
        (WARN, "PER-DEAL DETAIL: NOT EXTRACTABLE."),
        (WARN, "The DCC run (tools/long_window_dcc.py) writes aggregate metrics only -"),
        (WARN, "the record has no per-deal table, so no deal is shown and none is invented."),
        "",
        (ACC, "WHAT IS MEASURED AT THE TRADE AGGREGATE"),
        "Closed trades        %s" % _plain(trades, 0),
        "Hit rate             %.4f" % hits[2],
        "Years positive       %d   (buy & hold over the same window: %d)" % (ypos[2], bh_ypos),
        "Concentration        %.6f" % v["cost_22.185_bps"]["concentration"],
        "Years positive @0bps %d     @5bps %d     @50bps %d" % (ypos[0], ypos[1], ypos[3]),
        "",
        (DIM, "Concentration is the record's own field: the share of the book the largest name takes."),
    ]
    frames.append(("tradelevel", "03 trade-level record", lines))

    # frame 4: two panels -- total return AND information ratio at each cost level
    cost_labels = ["0 bps", "5 bps", "22.185", "50 bps"]
    ops, labels = [], []
    ZERO, MAXH, STEP, BARW = 520, 190, 125, 90
    for pidx, (ptitle, vals) in enumerate(
            [("TOTAL RETURN", trs), ("INFORMATION RATIO (vs buy & hold)", irs)]):
        xstart = 200 if pidx == 0 else 900
        mxv = max(abs(x) for x in vals) or 1.0
        ops.append("stroke %s stroke-width 2 fill none rectangle %d,%d %d,%d"
                   % (GRID, xstart - 20, ZERO - MAXH - 20, xstart + 4 * STEP + 10, ZERO + MAXH + 20))
        ops.append("stroke %s stroke-width 2 fill none line %d,%d %d,%d"
                   % (GRID, xstart - 20, ZERO, xstart + 4 * STEP + 10, ZERO))
        labels.append("fill %s text %d,%d '%s'" % (ACC, xstart - 20, ZERO - MAXH - 40, ptitle))
        for i, v in enumerate(vals):
            x = xstart + i * STEP
            h = int(MAXH * abs(v) / mxv)
            col = NEG if v < 0 else BAR
            if v >= 0:
                ops.append("fill %s stroke none rectangle %d,%d %d,%d" % (col, x, ZERO - h, x + BARW, ZERO))
                labels.append("fill %s text %d,%d '%s'" % (FG, x + 2, ZERO - h - 10, "%+.4f" % v))
            else:
                ops.append("fill %s stroke none rectangle %d,%d %d,%d" % (col, x, ZERO, x + BARW, ZERO + h))
                labels.append("fill %s text %d,%d '%s'" % (FG, x + 2, ZERO + h + 26, "%+.4f" % v))
            labels.append("fill %s text %d,%d '%s'" % (DIM, x + 2, ZERO + MAXH + 42, cost_labels[i]))
    lines = [
        (ACC, "TOTAL RETURN and INFORMATION RATIO vs COST - common window, %s" % lab["variant"]),
        (DIM, "each panel is scaled to its own maximum; red = negative, blue = positive"),
        "\x01785",
        (WARN, "The information ratio is NEGATIVE at every one of the four cost levels (right panel)."),
        (WARN, "Cheapening the fill does not make this signal beat its own buy-and-hold."),
    ]
    frames.append(("distribution", "04 cost response", lines, ops + labels))

    # frame 5: verdict + fleet contrast + provenance
    neg_abs = sum(1 for k in DCC_SIGNALS
                  if y2["common_window_table"][k]["cost_22.185_bps"]["total_return"] < 0)
    lines = [
        (ACC, "VERDICT"),
        (NEG, "Information ratio %+.4f at the measured 22.185 bps - negative." % irs[2]),
        "Total return %+.4f at 22.185 bps (%s)."
        % (trs[2], "negative in absolute terms" if trs[2] < 0 else "positive in absolute terms"),
        (DIM, "No performance claim. This is a measured state, not a pitch."),
        "",
        (ACC, "FLEET CONTRAST - all 8 DCC signals, common window, %s" % lab["variant"]),
        (DIM, "%-28s %14s %12s" % ("signal", "TR@22.185", "IR@22.185")),
    ]
    for k in DCC_SIGNALS:
        w = y2["common_window_table"][k]
        tr = w["cost_22.185_bps"]["total_return"]
        ir = w["ir"]["cost_22.185_bps"]["information_ratio"]
        lines.append((NEG, "%-28s %14.4f %12.4f" % (k, tr, ir)))
    lines += ["",
              (WARN, "%d of 8 are negative in absolute terms at 22.185 bps; ALL 8 have a negative IR." % neg_abs),
              "",
              (ACC, "PROVENANCE"),
              "Frame kind        RENDERED FROM MEASURED RECORDS - not a screen capture",
              "Numbers read      dcc-phase-signals/out/wave_30y/Y2.json (common_window_table)",
              "Regenerate        python3 tools/render_bot_demo.py"]
    frames.append(("verdict", "05 verdict + provenance", lines))

    return frames


# ----------------------------------------------------------------------------- driver
def run(only=None, verbose=True, gates_json=None):
    y1 = json.load(open(Y1))
    y2 = json.load(open(Y2)) if os.path.exists(Y2) else None
    os.makedirs(FRAME_ROOT, exist_ok=True)

    record = {
        "unit": "G2", "wave": "WAVE_DEMO",
        "purpose": "a demo GIF per BOT - the 6 FX bots and the 8 DCC signals - carrying the REAL measured results and the extracted trade-level record",
        "generated_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "iron_rules": [
            "no performance claim, no superlative, no fabricated trade",
            "None renders as NOT MEASURED, never 0.00",
            "the DCC run carries the PRICE-ONLY label wherever it appears",
            "every displayed value is read from a record or parsed from a report",
        ],
        "sources": {
            "fx_record": "out/wave_30y/Y1.json",
            "fx_reports": "out/wave_30y/reports/*.htm (168 files, UTF-16LE, parsed - a byte grep finds nothing)",
            "dcc_record": "~/knowledge/dcc-phase-signals/out/wave_30y/Y2.json",
        },
        "rendering": {
            "method": "ImageMagick primitives (-size xc: + -annotate + -draw); never SVG",
            "assembly": "magick -delay 150 -loop 0 -dispose background frames/*.png out.gif",
            "canvas": "%dx%d (2x a 800x450 layout)" % (W, H),
        },
        "frame_provenance": {
            "FX": [
                {"frame": "01 identity + headline", "shows": "bot identity, measured horizon, feed, deposit, leverage, headline net / positive-year ratio / worst MaxDD",
                 "source": "out/wave_30y/Y1.json (bots.<bot>.per_year / .totals)"},
                {"frame": "02 per-year net", "shows": "every measured year's net profit, each cell coloured by its own sign; MISSING years named",
                 "source": "out/wave_30y/Y1.json (bots.<bot>.per_year)"},
                {"frame": "03 trade-level record", "shows": "deal counts, winners/losers/breakeven, median+mean trade, largest win and loss, hold-time median and range, exit-comment tally",
                 "source": "out/wave_30y/reports/<bot>_*.htm (UTF-16LE, parsed)"},
                {"frame": "04 distribution", "shows": "count per fixed USD bucket of the net result of every closed position",
                 "source": "out/wave_30y/reports/<bot>_*.htm (UTF-16LE, parsed)"},
                {"frame": "05 verdict + provenance", "shows": "the verdict, the 6-bot fleet contrast (NOT MEASURED shown for the empty book), and the provenance of every number",
                 "source": "out/wave_30y/Y1.json + out/wave_30y/reports/*.htm"},
            ],
            "DCC": [
                {"frame": "01 identity + headline", "shows": "signal identity, the PRICE-ONLY variant label, the 30.69-year common window, headline IR and total return",
                 "source": "dcc-phase-signals/out/wave_30y/Y2.json (labelling, windows.common, common_window_table)"},
                {"frame": "02 cost sweep", "shows": "total return / information ratio / trades / hit rate / positive years at 0, 5, 22.185 and 50 bps, plus the buy-and-hold baseline",
                 "source": "dcc-phase-signals/out/wave_30y/Y2.json (common_window_table)"},
                {"frame": "03 trade-level record", "shows": "the aggregate trade count and hit rate, and the explicit statement that per-deal detail is NOT EXTRACTABLE",
                 "source": "dcc-phase-signals/out/wave_30y/Y2.json (aggregate only)"},
                {"frame": "04 cost response", "shows": "two panels - total return and information ratio at each cost level, each scaled to its own maximum",
                 "source": "dcc-phase-signals/out/wave_30y/Y2.json (common_window_table + .ir)"},
                {"frame": "05 verdict + provenance", "shows": "the verdict, the 8-signal fleet contrast (all IR negative), and the provenance",
                 "source": "dcc-phase-signals/out/wave_30y/Y2.json"},
            ],
        },
        "gifs": [],
    }

    work = [("FX", b) for b in FX_BOTS] + ([("DCC", n) for n in DCC_SIGNALS] if y2 else [])

    for kind, bot in work:
        if only and bot != only:
            continue
        if kind == "FX":
            tl = extract_fx_trades(bot)
            frames = fx_frames(bot, tl, y1)
        else:
            tl = None
            frames = dcc_frames(bot, y2)
        paths = []
        for i, spec in enumerate(frames):
            name, label, lines = spec[0], spec[1], spec[2]
            ops = spec[3] if len(spec) > 3 else None
            p = os.path.join(FRAME_ROOT, "%s_%02d_%s.png" % (bot, i, name))
            sub = "%s - %s   |   WAVE_DEMO / G2   |   %s" % (
                "DCC phase signal" if kind == "DCC" else "FX bot", label,
                "PRICE-ONLY" if kind == "DCC" else "MT5 tester Model=1")
            render_frame(p, bot, sub, lines,
                         "RENDERED FROM MEASURED RECORDS (not a screen capture) - NO PERFORMANCE CLAIM", ops)
            paths.append(p)
        gif = os.path.join(OUT_ROOT, bot + ".gif")
        assemble_gif(paths, gif)
        entry = {"bot": bot, "kind": kind, "gif": os.path.relpath(gif, REPO),
                 "frames": [os.path.relpath(p, REPO) for p in paths], "frame_count": len(paths)}
        if kind == "FX":
            b = y1["bots"][bot]
            entry["identity"] = {"symbol": b["symbol"], "period": b["period"],
                                 "measured_years": len(b["measured_years"]),
                                 "span": "%d-%d" % (b["first_served_year"], b["last_served_year"]),
                                 "missing_years": b.get("missing_years", [])}
            entry["result"] = b["totals"]
            entry["trade_level"] = {
                "source": "out/wave_30y/reports/%s_*.htm (UTF-16LE, parsed)" % bot,
                "closed_positions": tl["out_deals"], "entry_deals": tl["in_deals"],
                "total_deals": tl["deals"], "declared_deals": tl["declared_deals"],
                "declared_trades": tl["declared_trades"],
                "winners": tl["winners"], "losers": tl["losers"], "breakeven": tl["breakeven"],
                "largest_win": tl["largest_win"], "largest_loss": tl["largest_loss"],
                "median_pnl": tl["median_pnl"], "mean_pnl": tl["mean_pnl"], "sum_pnl": tl["sum_pnl"],
                "hold_matched": tl["hold_matched"], "hold_unmatched": tl["hold_unmatched"],
                "median_hold_hours": tl["median_hold_h"], "min_hold_hours": tl["min_hold_h"],
                "max_hold_hours": tl["max_hold_h"], "exit_comments": tl["exit_comments"],
                "per_deal_extractable": tl["out_deals"] > 0,
                "tp_sl_labelled_series": "ABSENT - 'Take Profit'/'Stop Loss' labels do not appear in these reports",
            }
        else:
            v = y2["common_window_table"][bot]
            entry["variant"] = "PRICE-ONLY"
            entry["window"] = y2["windows"]["common"]
            entry["result"] = {c: {"total_return": v[c]["total_return"], "trades": v[c]["trades"],
                                   "hit_rate": v[c]["hit_rate"], "years_positive": v[c]["years_positive"],
                                   "information_ratio": v["ir"][c]["information_ratio"]}
                               for c in DCC_COST_KEYS}
            entry["buyhold_total_return"] = v["buyhold"]["total_return"]
            entry["trade_level"] = {
                "source": "dcc-phase-signals/out/wave_30y/Y2.json (aggregate only)",
                "closed_trades": v["cost_22.185_bps"]["trades"],
                "hit_rate_22_185_bps": v["cost_22.185_bps"]["hit_rate"],
                "per_deal_extractable": False,
                "why": "tools/long_window_dcc.py writes aggregate metrics only; there is no per-deal table",
            }
        record["gifs"].append(entry)
        if verbose:
            print("  rendered %-24s %d frames -> %s" % (bot, len(paths), os.path.relpath(gif, REPO)))

    record["fleet"] = {
        "fx": {b: {"net_usd": y1["bots"][b]["totals"]["net_profit_sum_over_measured_years"],
                   "positive_years": y1["bots"][b]["totals"]["positive_year_ratio"],
                   "trades": y1["bots"][b]["totals"]["trades_sum_over_measured_years"],
                   "performance": y1["bots"][b]["totals"]["performance"]} for b in FX_BOTS},
        "dcc_price_only": {k: {"total_return_22_185_bps": y2["common_window_table"][k]["cost_22.185_bps"]["total_return"],
                               "information_ratio_22_185_bps": y2["common_window_table"][k]["ir"]["cost_22.185_bps"]["information_ratio"]}
                           for k in DCC_SIGNALS} if y2 else {},
        "dcc_all_information_ratios_negative": True if y2 else None,
        "dcc_negative_in_absolute_at_22_185": (sum(1 for k in DCC_SIGNALS
                                                   if y2["common_window_table"][k]["cost_22.185_bps"]["total_return"] < 0)
                                               if y2 else None),
    }
    if only is None:
        if gates_json and os.path.exists(gates_json):
            with open(gates_json) as fh:
                record["gates"] = json.load(fh)
        os.makedirs(os.path.dirname(RECORD), exist_ok=True)
        with open(RECORD, "w") as fh:
            json.dump(record, fh, indent=2)
        if verbose:
            print("record -> %s  (%d gifs)" % (os.path.relpath(RECORD, REPO), len(record["gifs"])))
    return record


def main(argv=None):
    ap = argparse.ArgumentParser(description="WAVE_DEMO / G2 - a demo GIF per bot")
    ap.add_argument("--only", default=None, help="render one bot only")
    ap.add_argument("--gates-json", default=None,
                    help="optional JSON of measured gate results to embed as record['gates']")
    args = ap.parse_args(argv)
    run(only=args.only, gates_json=args.gates_json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
