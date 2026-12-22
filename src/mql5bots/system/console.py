"""
System A — the OPERATOR CONSOLE.

The four on-chart panels are the system's interface to a human:

    Panel_Core     the shell      the frame and the tab strip
    Panel_Journal  journal tab    the account's own closed-deal statistics
    Panel_News     news tab       the economic-calendar blackout window
    Panel_Risk     risk tab       the account-level risk read-out

This module is the INTEGRATION of those four. It names them, states exactly what each
one puts in front of the operator, and states — just as exactly — what the operator
CANNOT do. The console is the system's interface to a human, NOT a control surface.

THE HONEST BOUNDARY, STATED FIRST
---------------------------------
Every panel here is READ-ONLY on the account. Not one of them places an order, sizes a
position on the account, or holds a risk budget. They render the account's real state,
including the losing one: a position down on its stop is drawn as ``LOSS -123.45``, not
hidden and not left as a bare negative a reader has to interpret.

A value a panel cannot compute renders the literal token ``NOT MEASURED`` — never a
fabricated ``0.00`` a reader would take for a measurement. A genuinely measured zero
still renders ``0.00``, so the two stay distinguishable.

THE TRADEOFF THIS CONSOLE DOES NOT PAPER OVER (Panel_News)
---------------------------------------------------------
The category's proven listing TRADES the news event — it takes a position into the
release. This system BLOCKS around it: Panel_News holds the operator out of the window
and shows when the block lifts. The two are not the same product. Blocking is the safer
product and the harder sell; the console states the veto, never a return.

INVARIANT: read-only-console — the console places no order, sizes nothing on the account
and holds no risk budget; it has no order path, and no order path may be added to it or
to any panel it integrates. ``read_only_violations`` asserts this over the source of the
console and of all four panels.

Provenance: the panel shape follows MQL5 Programming for Traders §7.1.10 Application of
graphic resources in trading (p1616) — an on-chart panel is a set of program-drawn chart
objects, and the editor embeds the plot id (ChartID) in the names it generates so several
charts can run the same source at once.

Hermetic and stdlib only. Python 3.9-compatible annotations only.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from ..panel import journal_view, risk_view
from ..panel.render import NOT_MEASURED, render_panel, render_table
from .chassis import (DCC_BASIS, DCC_MEASURED_COST_BPS, DCC_NEGATIVE_ABSOLUTE_AT_MEASURED_COST,
                      DCC_NEGATIVE_IR_COUNT, DCC_SIGNAL_COUNT, DCC_VARIANT, DCC_WINDOW, DCC_YEARS,
                      FX_DEPOSIT_USD, FX_FEED, FX_LEVERAGE, FX_LONG_HORIZON, long_horizon_verdict)

_HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))

# The console's own source, so its read-only boundary can be asserted like a panel's.
CONSOLE_SOURCE = os.path.abspath(__file__)

# A money row the console cannot compute renders this literal, never a fabricated 0.00.
LOSS_MARKER = "LOSS"

# An order path, in any of its forms. A panel (or the console) that carries any of these
# as CODE is no longer read-only. Kept as one module constant so the console's check and
# every panel's own check can never drift apart. Each token below is a quoted NAME, not a
# use — the console's self-check flags a token only where it appears as code.
ORDER_PATH: Tuple[str, ...] = (
    "OrderSend",
    "OrderClose",
    "OrderModify",
    "OrderDelete",
    "PositionOpen",
    "PositionClose",
    "PositionModify",
    "TRADE_ACTION_DEAL",
    "CTrade",
    "trade.Buy",
    "trade.Sell",
)


@dataclass(frozen=True)
class Panel:
    """One panel of the console: what it is, what it shows, and what it cannot do."""

    name: str
    source: str            # path relative to the repo root
    role: str              # "shell" | "tab"
    category: str
    shows: Tuple[str, ...]     # exactly what the operator SEES on this panel
    cannot: str                # exactly what this panel CANNOT do

    def path(self, root: str = REPO_ROOT) -> str:
        """Absolute path to the panel's source under `root`."""
        return os.path.join(root, self.source)


# The four panels, in the order the brief names them. Panel_Core is the shared shell;
# the other three are the tabs it hosts.
PANELS: Tuple[Panel, ...] = (
    Panel(
        name="Panel_Core",
        source="mql5/Panel_Core.mq5",
        role="shell",
        category="panel shell",
        shows=("bordered panel", "title", "tab buttons", "status"),
        cannot="The shell draws the frame and routes tab clicks; it sizes nothing and places no order.",
    ),
    Panel(
        name="Panel_Journal",
        source="mql5/Panel_Journal.mq5",
        role="tab",
        category="journal / dashboard",
        shows=("Performance", "Distribution", "Streaks and drawdown", "Timing"),
        cannot="Read-only: it reads the account's own closed deals; it places no orders and sizes nothing.",
    ),
    Panel(
        name="Panel_News",
        source="mql5/Panel_News.mq5",
        role="tab",
        category="news / calendar",
        shows=("status", "detail", "window", "blackout lifts in N min",
               "blackout events: N", "blocked currencies", "book",
               "calendar changes since poll: N"),
        cannot="Read-only: it BLOCKS around a news event and never sends a position into the release.",
    ),
    Panel(
        name="Panel_Risk",
        source="mql5/Panel_Risk.mq5",
        role="tab",
        category="risk management",
        shows=("Risk amount", "Position size", "Exposure", "Margin estimate",
               "Money at stop", "Unrealised P/L"),
        cannot="Read-only: it reports the account's risk and sizes nothing on the account.",
    ),
)

PANEL_NAMES: Tuple[str, ...] = tuple(p.name for p in PANELS)

# What the operator CANNOT do from the console. This is a deliverable, not a disclaimer:
# it is the boundary that separates the console from a control surface.
WHAT_THE_OPERATOR_CANNOT_DO: Tuple[str, ...] = (
    "place an order from any panel — no panel has an order path",
    "size a position on the account — the Risk panel's Position size row is an arithmetic "
    "read-out of the user's own input, not a pending order",
    "hold or widen a risk budget — the panels hold none; the risk caps live in the trading "
    "EAs, never in a panel",
    "close, modify or delete a position — the panels have no order path at all",
    "trade a news event — the News panel BLOCKS around it; the veto is shown as a value, "
    "never sent as a position",
    "change any value the account holds — the panels render the account's state; they do "
    "not control it",
)


# ------------------------------------------------------------------ reading the sources


def read_source(path: str) -> str:
    """Read one source file as text."""
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def _blank_literals(src: str) -> str:
    """Blank comment bodies and string/char literal contents, preserving offsets.

    The order-path check must flag a token USED as code, not a token merely NAMED. A panel
    may say "every entry passes a gate before OrderSend" in a comment, and the console names
    every token in ``ORDER_PATH`` to check for it — neither is an order path. Every non-newline
    character that is not live code becomes a space, so line numbers computed against the
    result still match the original file. Handles the comment forms of both languages involved
    (``//`` and ``/* */`` for MQL5, ``#`` for Python) and single- and triple-quoted literals.
    """
    out = list(src)
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        # Triple-quoted literal.
        if src[i:i + 3] in ('"""', "'''"):
            close = src.find(src[i:i + 3], i + 3)
            end = (close + 3) if close != -1 else n
            for j in range(i + 1, end):
                if src[j] != "\n":
                    out[j] = " "
            i = end
            continue
        if c in "\"'":
            quote = c
            i += 1
            while i < n:
                if src[i] == "\\":
                    out[i] = " "
                    if i + 1 < n and src[i + 1] != "\n":
                        out[i + 1] = " "
                    i += 2
                    continue
                if src[i] == quote:
                    i += 1
                    break
                if src[i] == "\n":
                    break
                out[i] = " "
                i += 1
            continue
        if c == "#":                                   # Python line comment / MQL5 directive
            while i < n and src[i] != "\n":
                out[i] = " "
                i += 1
            continue
        if c == "/" and i + 1 < n and src[i + 1] == "/":   # MQL5 line comment
            while i < n and src[i] != "\n":
                out[i] = " "
                i += 1
            continue
        if c == "/" and i + 1 < n and src[i + 1] == "*":   # MQL5 block comment
            out[i] = out[i + 1] = " "
            i += 2
            while i < n and not (src[i] == "*" and i + 1 < n and src[i + 1] == "/"):
                if src[i] != "\n":
                    out[i] = " "
                i += 1
            if i < n:
                out[i] = " "
                if i + 1 < n:
                    out[i + 1] = " "
                i += 2
            continue
        i += 1
    return "".join(out)


def order_path_hits(src: str) -> List[str]:
    """Order-path tokens present in `src` as CODE (empty == the source cannot reach the account).

    Comment and string bodies are blanked first, so a token that is only NAMED (in a comment
    explaining where the gate lives, or in the console's own ``ORDER_PATH`` list) is not a hit;
    a token used as a call or a constant is.
    """
    blanked = _blank_literals(src)
    return [token for token in ORDER_PATH if token in blanked]


def panel_order_path_violations(root: str = REPO_ROOT) -> Dict[str, List[str]]:
    """Per panel, the order-path tokens used as code in its source. Empty == read-only."""
    out: Dict[str, List[str]] = {}
    for panel in PANELS:
        path = panel.path(root)
        if not os.path.isfile(path):
            out[panel.name] = ["MISSING SOURCE: %s" % path]
            continue
        hits = order_path_hits(read_source(path))
        if hits:
            out[panel.name] = hits
    return out


def console_order_path_violations(src: Optional[str] = None) -> List[str]:
    """Order-path tokens the CONSOLE itself carries as code. Empty == the console is read-only."""
    text = read_source(CONSOLE_SOURCE) if src is None else src
    return order_path_hits(text)


def read_only_violations(root: str = REPO_ROOT) -> Dict[str, List[str]]:
    """The whole console's read-only boundary: the four panels AND the console itself.

    Empty dict == nothing here can place an order, size on the account, or hold a risk
    budget. A non-empty entry is a panel (or the console) that has grown an order path.
    """
    out = panel_order_path_violations(root)
    self_hits = console_order_path_violations()
    if self_hits:
        out["console.py"] = self_hits
    return out


def console_is_read_only(root: str = REPO_ROOT) -> bool:
    """True when neither the console nor any panel it integrates has an order path."""
    return not read_only_violations(root)


# ------------------------------------------------------------------ the shared renderers


def loss_cell(value: Optional[float]) -> str:
    """Render one money row the way every panel does.

    ``None`` (a value the console cannot compute) is the literal ``NOT MEASURED`` — never a
    fabricated ``0.00``. A negative is named ``LOSS`` rather than left as a bare negative a
    reader has to interpret. A genuinely measured zero still renders ``0.00``, so the two
    cases stay distinguishable on screen.
    """
    if value is None:
        return NOT_MEASURED
    if value < 0.0:
        return "%s %.2f" % (LOSS_MARKER, value)
    return "%.2f" % value


# The Panel_Risk row set, in the order the panel draws it.
RISK_ACCOUNT_ROWS: Tuple[str, ...] = ("Risk amount", "Position size", "Exposure", "Margin estimate")
RISK_MONEY_ROWS: Tuple[str, ...] = ("Money at stop", "Unrealised P/L")
RISK_ROWS: Tuple[str, ...] = RISK_ACCOUNT_ROWS + RISK_MONEY_ROWS


def render_risk_panel(account_equity: Optional[float], risk_pct: Optional[float],
                      stop_distance: Optional[float], open_positions: Optional[Sequence[object]],
                      money_at_stop: Optional[float] = None,
                      unrealised: Optional[float] = None,
                      width: int = 34) -> List[str]:
    """The Panel_Risk read-out, rendered through the shared fixed-width renderer.

    The four account rows come from the panel's own Python mirror
    (``mql5bots.panel.risk_view``). The two money rows are the MQL5 panel's own — the Python
    mirror does not compute them — so they are supplied by the caller and rendered through the
    shared loss renderer: a negative is named ``LOSS``, an absent value is ``NOT MEASURED``.
    """
    formatted = risk_view.format_rows(
        risk_view.risk_rows(account_equity, risk_pct, stop_distance, open_positions))
    state: Dict[str, object] = {"title": "RISK"}
    for label, value, _unit in formatted:
        state[label] = value                 # already a string ("100.00" or "NOT MEASURED")
    state["Money at stop"] = loss_cell(money_at_stop)
    state["Unrealised P/L"] = loss_cell(unrealised)
    return render_panel(state, [(row, row) for row in RISK_ROWS], width)


def render_journal_panel(stats: Dict[str, Optional[float]]) -> str:
    """The Panel_Journal read-out, rendered through the journal's own Python mirror.

    A statistic the deal book cannot yield renders the literal ``NOT MEASURED``; it is never
    printed as ``0``.
    """
    return journal_view.render_journal_pages_md(stats)


def render_news_status(blocked: Optional[bool], lifts_in_min: Optional[int] = None,
                       events: Optional[int] = None,
                       currencies: Optional[Sequence[str]] = None,
                       width: int = 34) -> List[str]:
    """The Panel_News BLOCKED / CLEAR read-out, from a caller-supplied calendar state.

    ``blocked=None`` means the calendar could not be read: the status is the literal
    ``NOT MEASURED``, never an invented ``CLEAR``. A blocked state shows when the blackout
    lifts, how many events are holding it and which currencies are blocked.
    """
    if blocked is None:
        status = NOT_MEASURED
    else:
        status = "BLOCKED" if blocked else "CLEAR"
    rows = [("status", status)]
    if blocked:
        rows.append(("blackout lifts in", NOT_MEASURED if lifts_in_min is None else "%d min" % lifts_in_min))
        rows.append(("blackout events", NOT_MEASURED if events is None else str(events)))
        rows.append(("blocked currencies", NOT_MEASURED if not currencies else " ".join(currencies)))
    state: Dict[str, object] = {"title": "NEWS"}
    for label, value in rows:
        state[label] = value
    return render_panel(state, [(label, label) for label, _v in rows], width)


# ------------------------------------------------------------------ the console view


def what_the_operator_sees() -> Dict[str, Tuple[str, ...]]:
    """Panel name -> exactly the items that panel puts in front of the operator."""
    return dict((panel.name, panel.shows) for panel in PANELS)


def render_tabs(width: int = 64) -> List[str]:
    """The console's tab strip as a fixed-width table: every line is exactly `width` chars."""
    rows = [[str(i + 1), panel.name, panel.role, panel.category]
            for i, panel in enumerate(PANELS)]
    return render_table(rows, ("#", "panel", "role", "category"), width)


def render_console(width: int = 64) -> str:
    """The whole console as text: the tab strip, what is seen, and what cannot be done."""
    lines: List[str] = ["System A - operator console (READ-ONLY)", ""]
    lines.append("Tabs:")
    lines.extend(render_tabs(width))
    lines.append("")
    lines.append("What the operator sees:")
    for panel in PANELS:
        lines.append("  %s: %s" % (panel.name, ", ".join(panel.shows)))
    lines.append("")
    lines.append("What the operator CANNOT do:")
    for item in WHAT_THE_OPERATOR_CANNOT_DO:
        lines.append("  - %s" % item)
    return "\n".join(lines) + "\n"


def read_only_report(root: str = REPO_ROOT) -> str:
    """A human-readable proof of the read-only boundary, one line per panel plus the console."""
    violations = read_only_violations(root)
    lines = ["console read-only boundary"]
    for panel in PANELS:
        hits = violations.get(panel.name)
        lines.append("  %-14s %s" % (panel.name, "ORDER PATH: %s" % hits if hits else "read-only"))
    self_hits = violations.get("console.py")
    lines.append("  %-14s %s" % ("console.py", "ORDER PATH: %s" % self_hits if self_hits else "read-only"))
    lines.append("  => %s" % ("READ-ONLY" if not violations else "VIOLATION"))
    return "\n".join(lines)


# ------------------------------------------------------------------ the long horizon
#
# The console's long-horizon read-out. The 14 bots were re-measured over the longest horizon the
# evidence supports; this renders that verdict for the operator. It is READ-ONLY, like every other
# panel — it reports the withheld state and places nothing. The one rule it must never break: a net
# the record did not measure (``None``) renders NOT MEASURED, never a fabricated ``0.00``.


def horizon_net_cell(net_usd: Optional[float]) -> str:
    """One long-horizon net, through the console's shared loss renderer.

    ``None`` (a bot that measured nothing over its horizon — e.g. Apex_QuoteLadder, 0 trades in 28
    years) is the literal ``NOT MEASURED``, never a fabricated ``0.00``. A genuinely measured zero
    still renders ``0.00``, so the two stay distinguishable on screen. Delegating to ``loss_cell`` is
    deliberate: the horizon surface and every panel must not drift apart on this rule.
    """
    return loss_cell(net_usd)


HORIZON_COLUMNS: Tuple[str, ...] = ("bot", "symbol", "served", "years", "net USD", "pos yrs", "trades")
HORIZON_TABLE_WIDTH = 140


def horizon_table(width: int = HORIZON_TABLE_WIDTH) -> List[str]:
    """The 6 FX bots over their long horizon as a fixed-width table, net through the loss renderer."""
    rows = [[rec.bot, rec.symbol, "%d-%d" % (rec.first_year, rec.last_year),
             "%d" % rec.years_measured, horizon_net_cell(rec.net_usd),
             rec.positive_year_ratio() or NOT_MEASURED, "%d" % rec.trades]
            for rec in FX_LONG_HORIZON]
    return render_table(rows, HORIZON_COLUMNS, width)


def render_long_horizon(width: int = HORIZON_TABLE_WIDTH) -> str:
    """The long-horizon verdict as text: the 6 FX bots AND the 8 DCC signals — all 14 WITHHELD.

    Carries the two semantics a reader must not lose: a net that was never measured renders
    ``NOT MEASURED`` (never ``0.00``), and GoldTrend's 1999-2003 are MISSING, not losses. The DCC
    block carries its ``PRICE-ONLY`` label. No performance claim — this reports, it does not re-tune.
    """
    verdict = long_horizon_verdict()
    lines: List[str] = ["System A - LONG-HORIZON verdict (all %d bots WITHHELD)"
                        % verdict["withheld_count"], ""]
    lines.append("FX  : %s; lev %s; deposit %.0f USD" % (FX_FEED, FX_LEVERAGE, FX_DEPOSIT_USD))
    lines.append("      served: EURUSD/GBPJPY 1999-2026 (28 measured years), "
                 "XAUUSD 2004-2026 (23 measured years)")
    lines.append("      a MISSING year is not a loss: Apex_GoldTrend 1999-2003 MISSING "
                 "(denominator 23, not 28)")
    lines.extend(horizon_table(width))
    lines.append("")
    lines.append("DCC : %s (%s years) -- %s, %s" % (DCC_WINDOW, DCC_YEARS, DCC_VARIANT, DCC_BASIS))
    lines.append("      %d signals; %d with a negative IR at every cost; %d of %d negative in "
                 "absolute terms at the measured %.3f bps"
                 % (DCC_SIGNAL_COUNT, DCC_NEGATIVE_IR_COUNT,
                    DCC_NEGATIVE_ABSOLUTE_AT_MEASURED_COST, DCC_SIGNAL_COUNT, DCC_MEASURED_COST_BPS))
    lines.append("")
    lines.append("No performance claim. Every one of the %d is withheld; this reports, it does not "
                 "re-tune." % verdict["withheld_count"])
    return "\n".join(lines) + "\n"
