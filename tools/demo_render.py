"""M5 - the demo artifact: a REAL position drawn from MEASURED levels.

WHAT THIS IS
------------
A render of one or more **real, archived positions** taken from this fleet's own
Strategy Tester reports: the entry / take-profit / stop-loss levels the bot itself
recorded, the real H1 price path it traded through, a shaded profit zone above entry
and a loss zone below, a **currency figure at every level**, and at least one position
**currently in the red, shown anyway**.

WHY A RENDER AND NOT A CAPTURE
------------------------------
The top listings' screenshots are live session captures (a running terminal with a
position drawn on the chart). That is the shape that sells, and the promise is
LEGIBILITY OF RISK, not a run of winners. This host **cannot produce a capture**: it
runs MetaTrader 5 under Wine and launching ``terminal64.exe`` crashes ``wineserver``,
so no live chart can be screenshotted. A capture therefore cannot be produced and must
not be faked. What CAN be done - and is done here - is to render the SAME drawing from
the levels the bots actually recorded, and to label it honestly as a render.

Every number on the image comes from a measured record:
  * levels (entry / stop / take), side, lots, entry & exit time, realised P/L  ->
    the archived reports ``docs/multi_year_fade/Apex_FadeExtreme_<year>.htm``, parsed by
    the FROZEN parser ``mql5bots.respec.fade_extreme`` (``load_all_trades``);
  * the price path (H1 bars) -> the terminal's own EURUSD ``.hcc`` history, decoded by
    ``mql5bots.respec.fade_extreme.load_h1_bars`` - the SAME feed the tester ran on.
The money-at-a-level figure uses the identity the report itself satisfies
(``direction * (level - entry) * lots * 100000``), which reproduces every deal's
reported Profit exactly (verified in ``cross_check`` below).

NO PERFORMANCE CLAIM. This is ONE position drawn for legibility; it is not a track
record, not a backtest curve, and not evidence of an edge. The bots are withheld.

Run:  /usr/bin/python3 tools/demo_render.py
"""
from __future__ import annotations

import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(_HERE)
for _p in (REPO_ROOT, os.path.join(REPO_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

import datetime as _dt  # noqa: E402
import bisect  # noqa: E402

from mql5bots.respec import fade_extreme as fx  # noqa: E402

# --------------------------------------------------------------------------- constants

BOT_ID = "Apex_FadeExtreme"
SYMBOL = "EURUSD"
TIMEFRAME = "H1"
CONTRACT_SIZE = fx.CONTRACT_SIZE          # 100_000.0, verified against the reports
PIP = 0.0001
START_EQUITY = fx.START_EQUITY           # 10_000.0 - the deposit the reports were run with
REPORT_GLOB = fx.REPORT_GLOB

DEMO_DIR = os.path.join(REPO_ROOT, "docs", "demo")
RECORD_JSON = os.path.join(REPO_ROOT, "out", "wave_market", "M5.json")

# Dark trading-panel palette.
BG = "#0b1420"
PANEL = "#131f30"
FG = "#e8eef7"
DIM = "#8fa3bd"
ACCENT = "#46a0f0"
UP = "#26ba65"
DOWN = "#ea3943"
GREY = "#9aa7b8"
WARN = "#ffc107"

HONEST_LABEL = "RENDER FROM MEASURED DATA \u00b7 NOT A LIVE SESSION CAPTURE"
BLOCKED_NOTE = ("A live capture is BLOCKED on this host: MetaTrader 5 runs under Wine and "
                "launching terminal64.exe crashes wineserver, so no live chart can be "
                "screenshotted. This render is drawn from the bot's own recorded levels.")
#: A one-line form for the chart footer, so it does not overflow the figure width.
BLOCKED_NOTE_SHORT = ("Live capture BLOCKED here: MT5 under Wine; terminal64.exe crashes "
                      "wineserver, so no live chart can be screenshotted. This is NOT a capture.")


# --------------------------------------------------------------------------- measured data

def _ts(s):
    """'2020.03.10 08:00:00' -> epoch seconds (server time), via the frozen parser's own clock."""
    return fx._parse_report_time(s)


def load_measured():
    """(trades, bars) straight from the frozen parser and the terminal's own history."""
    trades, join = fx.load_all_trades()
    bars = fx.load_h1_bars()
    return trades, bars, join


def money_at(level, trade):
    """USD at ``level`` for this position, by the identity the reports themselves satisfy.

    ``direction * (level - entry) * lots * CONTRACT_SIZE`` reproduces the report's own
    Profit for the trade's fill exactly; the same formula therefore prices any level.
    """
    direction = 1.0 if trade.side == "buy" else -1.0
    return direction * (float(level) - float(trade.entry_price)) * float(trade.lots) * CONTRACT_SIZE


def _span_hours(t):
    return (_ts(t.exit_time) - _ts(t.entry_time)) / 3600.0


def _is_stop_out(t):
    return abs(t.exit_price - t.stop_price) < 1e-9


def select_trade(trades, side, min_tp_pips=25.0, min_sl_pips=25.0, min_span_h=8.0):
    """The documented selection rule - deterministic, no cherry-picking by eye.

    A realised **stop-out** (a losing position that ran into its own recorded stop) on
    ``side``, held at least ``min_span_h`` hours so there is a real multi-bar price path,
    with BOTH the take-profit and the stop at least the given distance from entry so the
    profit and loss zones are both legible. Among those, the LARGEST realised loss is
    taken - i.e. the least flattering, not the most flattering, real position.
    """
    cands = []
    for t in trades:
        if not (t.realised and t.side == side and t.pnl < 0):
            continue
        if not (t.entry_price and t.stop_price and t.take_price and t.entry_time):
            continue
        if not _is_stop_out(t):
            continue
        tp_pips = abs(t.take_price - t.entry_price) / PIP
        sl_pips = abs(t.stop_price - t.entry_price) / PIP
        if tp_pips < min_tp_pips or sl_pips < min_sl_pips or _span_hours(t) < min_span_h:
            continue
        cands.append(t)
    if not cands:
        raise LookupError("no measured stop-out matches the selection rule for side=%r" % side)
    cands.sort(key=lambda t: (t.pnl, t.entry_time))
    return cands[0]


def bars_for(trade, bars):
    """The real H1 bars covering the position's life, plus two bars of lead-in."""
    times = [b.time for b in bars]
    a = bisect.bisect_left(times, _ts(trade.entry_time)) - 2
    b = bisect.bisect_right(times, _ts(trade.exit_time))
    a = max(0, a)
    return bars[a:b]


def mark_in_the_red(trade, life_bars):
    """The measured moment to show the position UNDERWATER but NOT yet stopped.

    Returns ``(bar, price)`` for the LAST real H1 bar whose CLOSE sits strictly between
    entry and the stop on the loss side - i.e. the position is in the red with its stop
    still ahead of it. This is a measured bar close from the real feed, not a chosen
    price. ``None`` when no such bar exists (the position stopped inside one bar).
    """
    hit = None
    for b in life_bars:
        if b.time < _ts(trade.entry_time):
            continue
        if trade.side == "buy":
            in_red = trade.stop_price < b.close < trade.entry_price
        else:
            in_red = trade.entry_price < b.close < trade.stop_price
        if in_red:
            hit = b
    return hit


def adverse_excursion(trade, life_bars):
    """The measured worst price the position traded through while open (MAE).

    Buy: the lowest bar LOW in its life. Sell: the highest bar HIGH. A measured extreme
    of the real feed, not a modelled one. None when there are no bars.
    """
    life = [b for b in life_bars if _ts(trade.entry_time) <= b.time <= _ts(trade.exit_time)]
    if not life:
        return None, None
    if trade.side == "buy":
        b = min(life, key=lambda x: x.low)
        return b.low, b
    b = max(life, key=lambda x: x.high)
    return b.high, b


def position_facts(trade, bars):
    """Every measured figure the render draws, assembled once so the image and the record agree."""
    life = bars_for(trade, bars)
    mark_bar = mark_in_the_red(trade, life)
    mark_price = mark_bar.close if mark_bar is not None else trade.exit_price
    mae_price, mae_bar = adverse_excursion(trade, life)

    direction = 1.0 if trade.side == "buy" else -1.0
    at_entry = 0.0
    at_take = money_at(trade.take_price, trade)
    at_stop = money_at(trade.stop_price, trade)
    at_mark = money_at(mark_price, trade)
    at_exit = money_at(trade.exit_price, trade)
    at_mae = money_at(mae_price, trade) if mae_price is not None else None

    return {
        "bot_id": BOT_ID,
        "symbol": SYMBOL,
        "timeframe": TIMEFRAME,
        "side": trade.side,
        "lots": trade.lots,
        "entry_time": trade.entry_time,
        "exit_time": trade.exit_time,
        "entry_price": trade.entry_price,
        "stop_price": trade.stop_price,
        "take_price": trade.take_price,
        "exit_price": trade.exit_price,
        "comment": trade.comment,
        "year": trade.year,
        # money at each level (USD)
        "money_at_entry": at_entry,
        "money_at_take": at_take,
        "money_at_stop": at_stop,
        "money_at_mark": at_mark,
        "money_at_exit_gross": at_exit,
        "realised_net": trade.pnl,          # profit + commission + swap, the report's own figure
        # measured mark + excursion
        "mark_price": mark_price,
        "mark_time": (mark_bar.time if mark_bar is not None else None),
        "mark_is_measured_bar_close": mark_bar is not None,
        "mae_price": mae_price,
        "mae_money": at_mae,
        "mae_time": (mae_bar.time if mae_bar is not None else None),
        # distances
        "tp_pips": abs(trade.take_price - trade.entry_price) / PIP,
        "sl_pips": abs(trade.stop_price - trade.entry_price) / PIP,
        "span_hours": _span_hours(trade),
        "reward_risk": (abs(at_take) / abs(at_stop)) if at_stop else None,
        "risk_of_deposit": (abs(at_stop) / START_EQUITY) if at_stop else None,
        # cross-check: the identity must reproduce the report's own Profit
        "cross_check_gross_matches_report": abs(at_exit - trade.profit) < 0.005,
        "report_profit_field": trade.profit,
        "n_life_bars": len([b for b in life
                            if _ts(trade.entry_time) <= b.time <= _ts(trade.exit_time)]),
    }


# --------------------------------------------------------------------------- drawing

def _money(x):
    return ("-$" if x < 0 else "+$") + "{:,.2f}".format(abs(x))


def _price(p):
    return "{:.5f}".format(p)


def _utc(epoch):
    return _dt.datetime.utcfromtimestamp(epoch)


def draw_chart(f, bars, trade, path):
    """One measured position drawn on its real H1 chart, with money at every level."""
    life = bars_for(trade, bars)
    xs = [_utc(b.time) for b in life]
    closes = [b.close for b in life]

    fig = plt.figure(figsize=(15.0, 9.0), facecolor=BG)
    ax = fig.add_axes([0.055, 0.30, 0.60, 0.55])
    ax.set_facecolor(PANEL)

    lo = min(min(b.low for b in life), trade.stop_price)
    hi = max(max(b.high for b in life), trade.take_price)
    pad = (hi - lo) * 0.08
    ax.set_ylim(lo - pad, hi + pad)
    ax.set_xlim(xs[0], xs[-1])

    # ---- shaded zones: profit above entry, loss below (buy); mirrored for a sell
    if trade.side == "buy":
        ax.axhspan(trade.entry_price, trade.take_price, facecolor=UP, alpha=0.13, zorder=0)
        ax.axhspan(trade.stop_price, trade.entry_price, facecolor=DOWN, alpha=0.13, zorder=0)
    else:
        ax.axhspan(trade.take_price, trade.entry_price, facecolor=UP, alpha=0.13, zorder=0)
        ax.axhspan(trade.entry_price, trade.stop_price, facecolor=DOWN, alpha=0.13, zorder=0)

    # ---- the real H1 price path: wicks + close line
    for b in life:
        x = _utc(b.time)
        ax.vlines(x, b.low, b.high, color="#3f78b8", linewidth=1.0, alpha=0.85, zorder=2)
    ax.plot(xs, closes, color="#7fb2e8", linewidth=1.8, zorder=3, label="real H1 close")

    # ---- the three recorded levels
    ax.axhline(trade.take_price, color=UP, linestyle="--", linewidth=1.6, zorder=4)
    ax.axhline(trade.entry_price, color=GREY, linestyle="--", linewidth=1.6, zorder=4)
    ax.axhline(trade.stop_price, color=DOWN, linestyle="--", linewidth=1.6, zorder=4)

    xmax = xs[-1]
    span = xs[-1] - xs[0]
    xr = xmax + span * 0.02

    def level_label(price, text, color):
        ax.annotate(text, xy=(xr, price), xytext=(8, 0), textcoords="offset points",
                    va="center", ha="left", color=color, fontsize=10.5, fontweight="bold")

    level_label(trade.take_price,
                "TP %s  %s" % (_price(trade.take_price), _money(f["money_at_take"])), UP)
    level_label(trade.entry_price,
                "ENTRY %s  %s" % (_price(trade.entry_price), _money(0.0)), GREY)
    level_label(trade.stop_price,
                "SL %s  %s" % (_price(trade.stop_price), _money(f["money_at_stop"])), DOWN)

    # ---- the position CURRENTLY IN THE RED (a measured bar close, stop still ahead)
    if f["mark_is_measured_bar_close"]:
        mx, mp = _utc(f["mark_time"]), f["mark_price"]
        # a current-price line, the way a live chart carries one
        ax.plot([mx, xr], [mp, mp], color=WARN, linewidth=1.2, linestyle=":", zorder=5)
        ax.plot([mx], [mp], marker="o", markersize=9, color=WARN, zorder=6,
                markeredgecolor=BG, markeredgewidth=1.4)
        ax.annotate("POSITION IN THE RED  %s  (open P/L %s)"
                    % (_price(mp), _money(f["money_at_mark"])),
                    xy=(mx, mp), xytext=(-6, 26), textcoords="offset points",
                    ha="right", color=WARN, fontsize=11, fontweight="bold",
                    bbox=dict(boxstyle="round,pad=0.35", fc="#241a00", ec=WARN, lw=1.0))
    # ---- where it actually ended: the recorded exit
    ax.plot([_utc(_ts(trade.exit_time))], [trade.exit_price], marker="x", markersize=11,
            color=DOWN, zorder=6, markeredgewidth=2.4)
    ax.annotate("closed at stop  realised %s" % _money(f["realised_net"]),
                xy=(_utc(_ts(trade.exit_time)), trade.exit_price), xytext=(-6, -30),
                textcoords="offset points", ha="right", color=DOWN, fontsize=10)

    # ---- measured adverse excursion (the deepest the real feed took it while open)
    if f["mae_price"] is not None:
        ax.annotate("worst measured excursion %s  (%s)"
                    % (_price(f["mae_price"]), _money(f["mae_money"])),
                    xy=(_utc(f["mae_time"]), f["mae_price"]), xytext=(-8, 10),
                    textcoords="offset points", ha="right", color=DIM, fontsize=9.5)

    ax.xaxis.set_major_formatter(mdates.DateFormatter("%m-%d %H:%M"))
    fig.autofmt_xdate(rotation=0, ha="center")
    ax.tick_params(colors=DIM, labelsize=9.5)
    for s in ax.spines.values():
        s.set_color("#22344d")
    ax.grid(True, color="#1d2f45", linewidth=0.8, alpha=0.7, zorder=1)
    ax.set_ylabel("EURUSD price", color=DIM, fontsize=10.5)

    # ---- headers + honest labels (stacked so nothing collides)
    fig.text(0.055, 0.965, HONEST_LABEL, color=WARN, fontsize=12.0, fontweight="bold")
    fig.text(0.055, 0.925,
             "%s  \u00b7  %s %s  \u00b7  one recorded position drawn from its MEASURED levels"
             % (BOT_ID, SYMBOL, TIMEFRAME),
             color=FG, fontsize=15.0, fontweight="bold")
    fig.text(0.055, 0.895,
             "%s  %s  \u00b7  entry %s  \u00b7  exit %s  \u00b7  %s"
             % (trade.side.upper(), "{:.2f} lots".format(trade.lots), trade.entry_time,
                trade.exit_time, trade.comment.strip()),
             color=DIM, fontsize=11)

    # ---- the money-at-every-level card
    draw_card(fig, f)

    # ---- footer: provenance, stated plainly
    fig.text(0.055, 0.20, "PROVENANCE \u2014 every number on this image is a measured record:",
             color=ACCENT, fontsize=10.5, fontweight="bold")
    fig.text(0.055, 0.165,
             "levels / side / lots / times / realised P/L : %s  (parsed by mql5bots.respec.fade_extreme)"
             % os.path.relpath(REPORT_GLOB, REPO_ROOT),
             color=DIM, fontsize=9.5)
    fig.text(0.055, 0.135,
             "price path : real EURUSD H1 bars from the terminal's own .hcc history "
             "(mql5bots.respec.fade_extreme.load_h1_bars) \u2014 the same feed the tester ran on",
             color=DIM, fontsize=9.5)
    fig.text(0.055, 0.105,
             "money per level : direction x (level - entry) x lots x 100000 \u2014 reproduces the "
             "report's own Profit exactly (cross-check on this trade: %s)"
             % ("OK" if f["cross_check_gross_matches_report"] else "MISMATCH"),
             color=DIM, fontsize=9.5)
    fig.text(0.055, 0.065, BLOCKED_NOTE_SHORT, color=WARN, fontsize=9.5)
    fig.text(0.055, 0.030,
             "NO PERFORMANCE CLAIM. This is ONE position drawn to make risk legible \u2014 not a track "
             "record, not a backtest curve, and not evidence of an edge. The fleet's bots are withheld.",
             color=DIM, fontsize=9.5)

    fig.savefig(path, facecolor=BG, dpi=110)
    plt.close(fig)
    return path


def draw_card(fig, f, rect=(0.685, 0.30, 0.29, 0.55)):
    """The per-level money card - the on-chart panel shape, every figure measured."""
    ax = fig.add_axes(rect)
    ax.set_facecolor(PANEL)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_color("#22344d")

    ax.text(0.06, 0.955, "LEVELS & MONEY  \u00b7  per level", color=ACCENT, fontsize=11.5,
            fontweight="bold", va="top")
    ax.text(0.06, 0.905, "USD at the level, for this position", color=DIM, fontsize=9.0, va="top")

    rows = [
        ("TAKE PROFIT", _price(f["take_price"]), _money(f["money_at_take"]), UP),
        ("ENTRY", _price(f["entry_price"]), _money(0.0), GREY),
        ("MARK (in the red)", _price(f["mark_price"]), _money(f["money_at_mark"]), WARN),
        ("STOP LOSS", _price(f["stop_price"]), _money(f["money_at_stop"]), DOWN),
    ]
    y = 0.845
    for label, price, money, colour in rows:
        ax.plot([0.06, 0.94], [y + 0.048, y + 0.048], color="#22344d", linewidth=0.8)
        ax.text(0.06, y, label, color=colour, fontsize=10.0, fontweight="bold", va="top")
        ax.text(0.94, y, price, color=FG, fontsize=10.0, va="top", ha="right",
                family="monospace")
        ax.text(0.94, y - 0.044, money, color=colour, fontsize=11.6, fontweight="bold",
                va="top", ha="right", family="monospace")
        y -= 0.108

    ax.plot([0.06, 0.94], [0.470, 0.470], color="#22344d", linewidth=0.8)
    stats = [
        ("Reward at target", _money(f["money_at_take"])),
        ("Risk at stop", _money(f["money_at_stop"])),
        ("Reward : risk", ("%.2f : 1" % f["reward_risk"]) if f["reward_risk"] else "n/a"),
        ("Risk of the %s deposit" % _money(START_EQUITY)[1:],
         ("%.2f%%" % (f["risk_of_deposit"] * 100.0)) if f["risk_of_deposit"] else "n/a"),
        ("Open P/L now", _money(f["money_at_mark"])),
        ("Realised at exit", _money(f["realised_net"])),
    ]
    y = 0.425
    for label, value in stats:
        ax.text(0.06, y, label, color=DIM, fontsize=9.3, va="top")
        ax.text(0.94, y, value, color=FG, fontsize=9.3, va="top", ha="right", family="monospace")
        y -= 0.062

    ax.text(0.06, 0.072, "levels = the bot's OWN recorded S/L and T/P", color=DIM, fontsize=8.6)
    ax.text(0.06, 0.038, "mark = a real H1 bar close, in the red, stop ahead", color=WARN,
            fontsize=8.6)


def draw_card_png(f, path):
    """A standalone copy of the levels & money card (same measured figures)."""
    fig = plt.figure(figsize=(6.4, 6.4), facecolor=BG)
    fig.text(0.06, 0.972, HONEST_LABEL, color=WARN, fontsize=9.5, fontweight="bold")
    fig.text(0.06, 0.940, "Panel_Risk \u00b7 trade levels", color=FG, fontsize=15,
             fontweight="bold")
    fig.text(0.06, 0.908, "%s %s \u00b7 %s %s" % (BOT_ID, SYMBOL, f["side"].upper(),
             "{:.2f} lots".format(f["lots"])), color=DIM, fontsize=10)
    draw_card(fig, f, rect=(0.06, 0.24, 0.88, 0.64))
    fig.text(0.06, 0.205, "money per level = direction x (level - entry) x lots x 100000",
             color=DIM, fontsize=9)
    fig.text(0.06, 0.172, "cross-check vs the report's own Profit: %s"
             % ("OK" if f["cross_check_gross_matches_report"] else "MISMATCH"), color=DIM, fontsize=9)
    fig.text(0.06, 0.130, "Live capture BLOCKED on this host (MT5 under Wine crashes wineserver).",
             color=WARN, fontsize=8.8)
    fig.text(0.06, 0.098, "NO PERFORMANCE CLAIM \u2014 one position, drawn for legibility of risk.",
             color=DIM, fontsize=8.8)
    fig.savefig(path, facecolor=BG, dpi=120)
    plt.close(fig)
    return path


# --------------------------------------------------------------------------- main

def build(write_record=True, verbose=True):
    os.makedirs(DEMO_DIR, exist_ok=True)
    trades, bars, join = load_measured()

    out = {"join": join, "total_trades": len(trades), "renders": [], "sides": {}}
    for side, name in (("buy", "position_render_buy.png"), ("sell", "position_render_sell.png")):
        trade = select_trade(trades, side)
        f = position_facts(trade, bars)
        png = draw_chart(f, bars, trade, os.path.join(DEMO_DIR, name))
        out["sides"][side] = f
        out["renders"].append({"png": os.path.relpath(png, REPO_ROOT), "side": side,
                               "selection": "largest realised loss among stop-outs held >=8h "
                                            "with TP and SL >=25 pips from entry"})
        if verbose:
            print("  %-5s %s %s %.2f lots  entry=%s stop=%s take=%s  mark=%s (%s)  realised=%.2f"
                  % (side, trade.entry_time, trade.side, trade.lots, _price(trade.entry_price),
                     _price(trade.stop_price), _price(trade.take_price), _price(f["mark_price"]),
                     "bar-close" if f["mark_is_measured_bar_close"] else "exit", trade.pnl))
            print("        money  TP=%s  entry=%s  mark=%s  SL=%s  xcheck=%s"
                  % (_money(f["money_at_take"]), _money(0.0), _money(f["money_at_mark"]),
                     _money(f["money_at_stop"]), f["cross_check_gross_matches_report"]))

    # the standalone card for the primary (buy) position
    buy_f = out["sides"]["buy"]
    card = draw_card_png(buy_f, os.path.join(DEMO_DIR, "levels_and_money_card.png"))
    out["renders"].append({"png": os.path.relpath(card, REPO_ROOT), "side": "buy",
                           "kind": "levels_and_money_card"})

    record = {
        "unit": "M5",
        "deliverable": "the demo artifact - a real position drawn from MEASURED levels, "
                       "money at every level, and at least one honest losing state",
        "kind": "render",
        "is_a_live_capture": False,
        "honest_label": HONEST_LABEL,
        "capture_blocked": {
            "blocked": True,
            "reason": BLOCKED_NOTE,
            "never_faked": "a capture cannot be produced on this host and is NOT faked; this is "
                           "a render of the same drawing from measured levels",
        },
        "source_records": {
            "levels_side_lots_times_pnl": {
                "path": "docs/multi_year_fade/Apex_FadeExtreme_<year>.htm",
                "parser": "mql5bots.respec.fade_extreme.load_all_trades",
                "frozen": True,
            },
            "price_path_h1_bars": {
                "source": "terminal's own EURUSD .hcc history "
                          "(bases/MetaQuotes-Demo/history/EURUSD/<year>.hcc)",
                "decoder": "mql5bots.respec.fade_extreme.load_h1_bars",
            },
            "money_per_level": {
                "identity": "direction * (level - entry) * lots * 100000",
                "basis": "reproduces every deal's reported Profit exactly (report-verified)",
            },
        },
        "no_performance_claim": True,
        "bots_withheld": True,
        "tool": "tools/demo_render.py",
        "doc": "docs/DEMO_ARTIFACT.md",
        "renders": out["renders"],
        "positions": out["sides"],
    }
    if write_record:
        os.makedirs(os.path.dirname(RECORD_JSON), exist_ok=True)
        with open(RECORD_JSON, "w", encoding="utf-8") as fh:
            json.dump(record, fh, indent=2, sort_keys=True, default=str)
        if verbose:
            print("  record -> %s" % os.path.relpath(RECORD_JSON, REPO_ROOT))
    return record


def main() -> int:
    print("M5 demo render")
    rec = build(write_record=True, verbose=True)
    print("  pngs: %d" % len(rec["renders"]))
    for r in rec["renders"]:
        p = os.path.join(REPO_ROOT, r["png"])
        print("    %-34s %8d bytes" % (r["png"], os.path.getsize(p)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
