#!/usr/bin/env python3
"""Compare each bot's information ratio on FX against its information ratio on US500.

WHAT THIS TOOL DOES
-------------------
It READS delivered records and lays two measurements of the same bot side by side. It runs no
backtest, tunes no parameter, promotes nothing, and computes no new performance figure. Every IR
in its output is copied from a record that already holds it, and every figure carries the record
it came from.

THE DEFECT THIS TOOL EXISTS TO PREVENT
--------------------------------------
An information ratio is only comparable to another information ratio measured on the SAME window
(and, to a lesser degree, at the same cost basis). This programme has shipped that defect five
times, so the guard is structural rather than documentary:

  * `ir_gap()` RAISES `IncomparableWindowError` when the two sides were measured over different
    dates. It cannot return a gap for a pair it is not allowed to compare, so the mistake is not
    expressible at a call site.
  * a row whose two windows differ is reported as `NOT COMPARABLE` with the two windows named and
    the length ratio given, and its gap is `None` -- never 0, never a number.
  * a different cost basis is recorded as a `confound` on the row rather than as a blocker: the
    gap is still reported, labelled with the bps difference that is inside it.

`None` is NOT MEASURED, never 0. A bot with no US500 measurement has `us500.ir = None`, its gap is
`None`, and the row says why. An absent `out/wave_us500/U1.json` is a BLOCKED comparison, which is
an outcome, not a crash: this tool exits 0.

INPUTS (read-only; nothing under out/ is written except this unit's own record)
-----------------------------------------------------------------------------
  out/wave_alpha/A2.json       the six FX bots' IR against buy-and-hold per cost level, on the
                               full measured horizon (28y EURUSD/GBPJPY, 23y XAUUSD)
  out/wave_30y/Y1.json         the horizon each FX bot was actually measured on, per year
  out/wave_us500/U1.json       this wave's US500 run (absent until U1 lands)

OUTPUT
------
  out/wave_us500/U2.json       the per-bot comparison, the window each side was measured on, and
                               the comparability verdict for every pair

Run:
    env -u PYTHONPATH /usr/bin/python3 tools/ir_by_instrument.py            # write the record
    env -u PYTHONPATH /usr/bin/python3 tools/ir_by_instrument.py --print    # table only
    env -u PYTHONPATH /usr/bin/python3 tools/ir_by_instrument.py --us500 P  # alternate U1 path

This module imports only the standard library, so it runs from a plain shell with no PYTHONPATH.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from typing import Any, Dict, List, Optional, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HERE)

FX_IR_RECORD = os.path.join(_REPO, "out", "wave_alpha", "A2.json")
FX_HORIZON_RECORD = os.path.join(_REPO, "out", "wave_30y", "Y1.json")
US500_RECORD = os.path.join(_REPO, "out", "wave_us500", "U1.json")
DEFAULT_OUT = os.path.join(_REPO, "out", "wave_us500", "U2.json")

#: Units the comparison is reported in. Declared once so no row can be read without them.
UNITS = {"information_ratio": "ratio against buy-and-hold on the identical window; dimensionless"}

#: IR keys a U1 record might carry, in the order this tool prefers them. U1's schema did not exist
#: when this tool was written, so the reader is tolerant BY KEY SET and records which key it used.
_IR_KEYS = (
    "information_ratio_vs_buyhold",
    "ir_vs_buyhold",
    "information_ratio",
    "ir",
)
#: Cost keys, same reasoning. The first hit is reported as the cost actually charged.
_COST_KEYS = (
    "measured_cost_bps",
    "cost_bps",
    "cost_bps_level",
    "measured_mean_bps_per_change",
)
_START_KEYS = ("window_start", "start", "from", "from_date", "first_year")
_END_KEYS = ("window_end", "end", "to", "to_date", "last_year")


class IncomparableWindowError(ValueError):
    """Two IRs measured over different dates cannot be subtracted. Raised, never papered over."""


# --------------------------------------------------------------------------- window arithmetic
#: A Window is (start, end, granularity). Granularity is 'day' when both bounds were recorded as
#: dates and 'year' when the record only holds year integers. The distinction is carried all the
#: way into the report, because "1999..2026" and "1999-01-01..2026-12-31" are NOT the same claim:
#: the first cannot exclude a few weeks of difference inside the boundary years.
Window = Tuple[dt.date, dt.date, str]


def _as_date(value: Any, role: str = "start") -> Optional[dt.date]:
    """Coerce a year int, an ISO date, or an MT5 dotted date into a date. None if not a date."""
    if value is None:
        return None
    if isinstance(value, dt.date):
        return value
    if isinstance(value, int) and not isinstance(value, bool):
        if 1900 < value < 2200:
            return dt.date(value, 12, 31) if role == "end" else dt.date(value, 1, 1)
        return None
    if isinstance(value, float) and value.is_integer():
        return _as_date(int(value), role)
    text = str(value).strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%Y.%m.%d", "%Y/%m/%d"):
        try:
            return dt.datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    if text.isdigit() and 1900 < int(text) < 2200:
        return _as_date(int(text), role)
    return None


def _is_bare_year(value: Any) -> bool:
    if isinstance(value, bool) or value is None:
        return False
    if isinstance(value, int):
        return 1900 < value < 2200
    if isinstance(value, float):
        return value.is_integer() and 1900 < value < 2200
    text = str(value).strip()
    return text.isdigit() and 1900 < int(text) < 2200


def make_window(start_raw: Any, end_raw: Any) -> Optional[Window]:
    """Build a Window from two recorded bounds, keeping the granularity the record supports."""
    start = _as_date(start_raw, "start")
    end = _as_date(end_raw, "end")
    if start is None or end is None or end < start:
        return None
    granularity = "year" if (_is_bare_year(start_raw) and _is_bare_year(end_raw)) else "day"
    return (start, end, granularity)


def parse_window(text: str) -> Optional[Window]:
    """Parse a recorded window string like '1999-01-01..2026-12-31'. None if it is not one."""
    if not text or ".." not in text:
        return None
    left, right = text.split("..", 1)
    return make_window(left, right)


def window_label(window: Optional[Window]) -> str:
    if not window:
        return "NOT RECORDED"
    start, end, gran = window
    if gran == "year":
        return "%d..%d (year bounds)" % (start.year, end.year)
    return "%s..%s" % (start.isoformat(), end.isoformat())


def window_years(window: Optional[Window]) -> Optional[float]:
    if not window:
        return None
    return round((window[1] - window[0]).days / 365.25, 3)


def same_window(a: Window, b: Window) -> bool:
    """True when the two windows can honestly be called the same measurement period."""
    if a[2] == "day" and b[2] == "day":
        return a[0] == b[0] and a[1] == b[1]
    if a[2] == "year" and b[2] == "year":
        return a[0].year == b[0].year and a[1].year == b[1].year
    # Mixed granularity: the dated window must sit INSIDE the year-bounded one. A caller that reads
    # True here still gets the boundary-year caveat recorded by `comparability()`.
    year_w, day_w = (a, b) if a[2] == "year" else (b, a)
    return year_w[0].year <= day_w[0].year and day_w[1].year <= year_w[1].year


# --------------------------------------------------------------------------- the two sides
class Side:
    """One instrument's measurement of one bot. Absence is a status, never a zero."""

    def __init__(
        self,
        instrument: str,
        ir: Optional[float],
        window: Optional[Window],
        cost_bps: Optional[float],
        years: Optional[float],
        status: str,
        source: str,
        note: str = "",
        extra: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.instrument = instrument
        self.ir = ir
        self.window = window
        self.cost_bps = cost_bps
        self.years = years
        self.status = status
        self.source = source
        self.note = note
        self.extra = extra or {}

    @property
    def measured(self) -> bool:
        return self.ir is not None and self.window is not None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "instrument": self.instrument,
            "status": self.status,
            "information_ratio_vs_buyhold": self.ir,
            "window": window_label(self.window),
            "window_granularity": self.window[2] if self.window else None,
            "window_years": self.years,
            "cost_bps_charged": self.cost_bps,
            "source": self.source,
            "note": self.note,
            "extra": self.extra,
        }


def _fmt_ir(value: Optional[float]) -> str:
    return "NOT MEASURED" if value is None else "%+.4f" % value


# --------------------------------------------------------------------------- comparison
def comparability(fx: Side, us: Side) -> Dict[str, Any]:
    """Decide whether two sides may be subtracted, and say why in words a reader can audit."""
    if not fx.measured:
        return {
            "verdict": "NOT MEASURED",
            "reason": "the FX side carries no information ratio (%s)" % fx.status,
            "gap_is_valid": False,
        }
    if not us.measured:
        return {
            "verdict": "NOT MEASURED",
            "reason": "the US500 side carries no information ratio (%s)" % us.status,
            "gap_is_valid": False,
        }
    if not same_window(fx.window, us.window):  # type: ignore[arg-type]
        fx_years = fx.years or window_years(fx.window)  # type: ignore[arg-type]
        us_years = us.years or window_years(us.window)  # type: ignore[arg-type]
        shorter, longer = sorted([fx_years, us_years])  # type: ignore[type-var]
        ratio = (longer / shorter) if shorter else None
        return {
            "verdict": "NOT COMPARABLE",
            "reason": (
                "the two IRs were measured on DIFFERENT windows -- FX %s (%s y) vs US500 %s "
                "(%s y), a length ratio of %s. A gap is not computed and the two numbers are not "
                "averaged or ranked against each other."
                % (
                    window_label(fx.window),
                    fx_years,
                    window_label(us.window),
                    us_years,
                    "n/a" if ratio is None else "%.2fx" % ratio,
                )
            ),
            "gap_is_valid": False,
            "window_length_ratio": None if ratio is None else round(ratio, 3),
        }
    caveat = None
    if fx.window[2] == "year" or us.window[2] == "year":  # type: ignore[index]
        caveat = (
            "both sides are recorded only as YEAR BOUNDS, so the two runs can still differ by the "
            "part-year inside the boundary years; the comparison is at year granularity and no "
            "claim is made about a sub-year alignment"
        )
    confound = None
    if fx.cost_bps is not None and us.cost_bps is not None:
        if abs(fx.cost_bps - us.cost_bps) > 1e-9:
            confound = (
                "the windows match but the COST BASES differ by %.3f bps (FX %.3f vs US500 %.3f); "
                "the gap therefore mixes an instrument effect with a cost effect"
                % (abs(fx.cost_bps - us.cost_bps), fx.cost_bps, us.cost_bps)
            )
    return {
        "verdict": "COMPARABLE" if confound is None else "COMPARABLE (cost-basis confound)",
        "reason": "same window: %s" % window_label(fx.window),
        "granularity_caveat": caveat,
        "gap_is_valid": True,
        "cost_basis_confound": confound,
    }


def ir_gap(fx: Side, us: Side) -> float:
    """US500 IR minus FX IR. RAISES rather than comparing different windows."""
    if not fx.measured or not us.measured:
        raise IncomparableWindowError(
            "a gap needs two measured IRs; FX=%r US500=%r" % (fx.ir, us.ir)
        )
    if not same_window(fx.window, us.window):  # type: ignore[arg-type]
        raise IncomparableWindowError(
            "the two sides are on different windows (%s vs %s); no gap exists"
            % (window_label(fx.window), window_label(us.window))
        )
    return us.ir - fx.ir  # type: ignore[operator]


# --------------------------------------------------------------------------- loading the FX side
def _first_key(block: Dict[str, Any], keys: Tuple[str, ...]) -> Optional[Any]:
    for k in keys:
        if k in block and block[k] is not None:
            return block[k]
    return None


def load_fx_side(path: str = FX_IR_RECORD, horizon_path: str = FX_HORIZON_RECORD) -> Dict[str, Any]:
    """Read the six FX bots' IR out of the record that measured them. Nothing is retyped."""
    if not os.path.exists(path):
        return {"status": "FX RECORD MISSING", "path": path, "bots": {}, "cost_bps": None}
    with open(path, "r", encoding="utf-8") as fh:
        record = json.load(fh)

    cost_bps = (record.get("cost_model") or {}).get("measured_mean_bps_per_change")
    per_bot = record.get("per_bot") or {}

    horizon_by_bot: Dict[str, Any] = {}
    near = horizon_path or FX_HORIZON_RECORD
    if os.path.exists(near):
        with open(near, "r", encoding="utf-8") as fh:
            horizon_by_bot = (json.load(fh) or {}).get("bots") or {}

    bots: Dict[str, Side] = {}
    crosscheck: List[Dict[str, Any]] = []
    for name in sorted(per_bot):
        block = per_bot[name] or {}
        ir_map = block.get("ir_vs_buyhold") or {}
        # The level the record declares as measured. Read it; do not assume 22.185.
        level = None
        if cost_bps is not None and str(cost_bps) in ir_map:
            level = str(cost_bps)
        elif ir_map:
            level = sorted(ir_map)[-1]
        ir = ir_map.get(level) if level else None

        start_raw = block.get("first_year")
        end_raw = block.get("last_year")
        window = make_window(start_raw, end_raw)

        symbol = block.get("symbol")
        status = "MEASURED" if ir is not None and window else "NOT MEASURED"
        note = ""
        if ir is None:
            note = str(block.get("status") or "no information ratio in the FX record")
        else:
            note = "IR against buy-and-hold on the identical window, at the %.3f bps measured cost" % (
                float(level) if level else float("nan")
            )

        # Cross-check A2's window against Y1's own served years. A disagreement is recorded.
        hz = horizon_by_bot.get(name) or {}
        a2_first = start_raw if _is_bare_year(start_raw) else (window[0].year if window else None)
        a2_last = end_raw if _is_bare_year(end_raw) else (window[1].year if window else None)
        if hz and a2_first is not None and hz.get("first_served_year") not in (None, a2_first):
            crosscheck.append(
                {
                    "bot": name,
                    "kind": "first-year disagreement",
                    "a2_first_year": a2_first,
                    "y1_first_served_year": hz.get("first_served_year"),
                }
            )
        if hz and a2_last is not None and hz.get("last_served_year") not in (None, a2_last):
            crosscheck.append(
                {
                    "bot": name,
                    "kind": "last-year disagreement",
                    "a2_last_year": a2_last,
                    "y1_last_served_year": hz.get("last_served_year"),
                }
            )

        bots[name] = Side(
            instrument="%s %s" % (symbol, block.get("period")),
            ir=ir,
            window=window,
            cost_bps=float(level) if level not in (None, "") else None,
            years=window_years(window),
            status=status,
            source=os.path.relpath(path, _REPO),
            note=note,
            extra={
                "symbol": symbol,
                "period": block.get("period"),
                "years_served": block.get("years_served"),
                "missing_years": block.get("missing_years"),
                "trades_total": block.get("trades_total"),
                "buyhold_total_return": block.get("buyhold_total_return"),
                "net_usd_at_this_cost": (block.get("net_usd") or {}).get(level),
                "ir_at_other_cost_levels": {
                    k: v for k, v in ir_map.items() if k != level
                },
                "record_status": block.get("status"),
                "positive_year_ratio": (
                    ((horizon_by_bot.get(name) or {}).get("totals") or {}).get("positive_year_ratio")
                ),
            },
        )

    return {
        "status": "READ",
        "path": os.path.relpath(path, _REPO),
        "horizon_path": os.path.relpath(horizon_path, _REPO),
        "cost_bps": cost_bps,
        "bots": bots,
        "crosscheck_findings": crosscheck,
    }


# --------------------------------------------------------------------------- loading the US500 side
def load_us500_side(path: str = US500_RECORD) -> Dict[str, Any]:
    """Read U1's per-bot US500 measurements. An absent record is BLOCKED, not an error."""
    if not os.path.exists(path):
        return {
            "status": "BLOCKED -- U1.json ABSENT",
            "path": os.path.relpath(path, _REPO),
            "bots": {},
            "cost_bps": None,
            "note": (
                "out/wave_us500/U1.json did not exist when this unit ran, so no bot has a US500 "
                "information ratio. Every US500 cell is NOT MEASURED and every gap is None. This "
                "is an ABSENCE OF A MEASUREMENT, never a zero, and it is not a bot failure."
            ),
        }

    with open(path, "r", encoding="utf-8") as fh:
        record = json.load(fh)

    # U1's schema is U1's to define. Find the per-bot block by looking for a mapping whose values
    # are dicts that carry an IR key, rather than hardcoding a key name.
    per_bot: Dict[str, Any] = {}
    for key in ("per_bot", "bots", "results", "per_bot_us500"):
        candidate = record.get(key)
        if isinstance(candidate, dict) and candidate:
            per_bot = candidate
            break
    if not per_bot:
        for key, value in record.items():
            if isinstance(value, dict) and value and all(isinstance(v, dict) for v in value.values()):
                if any(any(k in v for k in _IR_KEYS) for v in value.values()):
                    per_bot = value
                    break

    global_cost = None
    for holder in (record.get("cost") or {}, record.get("cost_model") or {}, record):
        if isinstance(holder, dict):
            found = _first_key(holder, _COST_KEYS)
            if isinstance(found, (int, float)):
                global_cost = float(found)
                break

    bots: Dict[str, Side] = {}
    for name in sorted(per_bot):
        block = per_bot[name] if isinstance(per_bot[name], dict) else {}
        ir_key = next((k for k in _IR_KEYS if k in block), None)
        raw_ir = block.get(ir_key) if ir_key else None
        ir = float(raw_ir) if isinstance(raw_ir, (int, float)) else None

        start_raw = _first_key(block, _START_KEYS)
        end_raw = _first_key(block, _END_KEYS)
        window = make_window(start_raw, end_raw)
        if window is None:
            window = parse_window(str(block.get("window") or ""))

        cost = _first_key(block, _COST_KEYS)
        cost = float(cost) if isinstance(cost, (int, float)) else global_cost

        if ir is None:
            status = "NOT MEASURED"
            note = "U1's record carries no buy-and-hold information ratio for this bot"
        elif window is None:
            status = "NOT MEASURED -- WINDOW NOT RECORDED"
            note = "an IR with no window cannot be compared, so it is not used"
        else:
            status = "MEASURED"
            note = "IR against buy-and-hold, read from U1's record under key %r" % ir_key

        bots[name] = Side(
            instrument=str(block.get("instrument") or block.get("symbol") or "US500"),
            ir=ir if window else None,
            window=window,
            cost_bps=cost,
            years=window_years(window),
            status=status,
            source=os.path.relpath(path, _REPO),
            note=note,
            extra={"ir_key_used": ir_key, "record_block": block},
        )

    return {
        "status": "READ",
        "path": os.path.relpath(path, _REPO),
        "cost_bps": global_cost,
        "bots": bots,
        "note": "",
    }


def observe_u1_progress(path: str = US500_RECORD) -> Dict[str, Any]:
    """Note whether U1 is IN FLIGHT, because an in-flight run is not a measurement either.

    U1's probe reports are one-year windows with no buy-and-hold comparator, so they cannot be
    turned into an information ratio. They are counted here only so a reader knows a US500
    measurement is being produced, and they are explicitly excluded from every table.
    """
    probe_dir = os.path.join(os.path.dirname(path), "probe")
    reports: List[str] = []
    if os.path.isdir(probe_dir):
        reports = sorted(f for f in os.listdir(probe_dir) if f.lower().endswith(".htm"))
    if os.path.exists(path):
        return {"state": "LANDED", "probe_reports_on_disk": len(reports), "usable": True}
    if reports:
        return {
            "state": "IN FLIGHT -- U1 probe reports on disk, no U1.json",
            "probe_reports_on_disk": len(reports),
            "latest_probe_report": reports[-1],
            "usable": False,
            "note": (
                "U1's probe runs exist but carry no buy-and-hold comparator and are single-year "
                "windows, so they supply NO information ratio and are excluded from every table. "
                "Their existence is recorded so the absence is read as 'not yet measured', not as "
                "'measured and empty'."
            ),
        }
    return {"state": "ABSENT -- no U1.json and no probe reports", "probe_reports_on_disk": 0, "usable": False}


# --------------------------------------------------------------------------- the record
def build_record(us500_path: str = US500_RECORD) -> Dict[str, Any]:
    fx = load_fx_side()
    us = load_us500_side(us500_path)
    u1_progress = observe_u1_progress(us500_path)

    rows: List[Dict[str, Any]] = []
    names = sorted(set(fx["bots"]) | set(us["bots"]))
    for name in names:
        fx_side = fx["bots"].get(
            name,
            Side("FX", None, None, None, None, "NOT MEASURED", fx["path"], "no FX row for this bot"),
        )
        us_side = us["bots"].get(
            name,
            Side(
                "US500",
                None,
                None,
                None,
                None,
                us["status"] if us["status"] != "READ" else "NOT MEASURED",
                us["path"],
                us["note"] or "no US500 row for this bot",
            ),
        )
        verdict = comparability(fx_side, us_side)
        gap = None
        if verdict["gap_is_valid"]:
            gap = ir_gap(fx_side, us_side)

        improved = None
        if gap is not None:
            improved = gap > 0
        rows.append(
            {
                "bot": name,
                "fx": fx_side.to_dict(),
                "us500": us_side.to_dict(),
                "gap_us500_minus_fx": gap,
                "ir_improves_on_us500": improved,
                "improvement_size": gap if (gap is not None and gap > 0) else None,
                "still_negative_after_improvement": (
                    None
                    if gap is None
                    else (gap > 0 and (us_side.ir is not None and us_side.ir <= 0))
                ),
                "comparability": verdict,
                "labels": {
                    "fx_ir": "FETCHED from %s" % fx_side.source,
                    "us500_ir": (
                        "FETCHED from %s" % us_side.source
                        if us_side.ir is not None
                        else "NOT MEASURED (no US500 IR exists)"
                    ),
                    "gap": "INFERRED (subtraction of two FETCHED numbers)" if gap is not None else "NOT COMPUTED",
                },
            }
        )

    measured_pairs = [r for r in rows if r["gap_us500_minus_fx"] is not None]
    comparable = [r for r in rows if r["comparability"]["verdict"].startswith("COMPARABLE")]
    improved_rows = [r for r in rows if r["ir_improves_on_us500"]]

    if not us["bots"] and us["status"] != "READ":
        comparison_status = "BLOCKED ON U1"
        comparison_note = (
            "U1 has not landed, so no bot has a US500 information ratio and no gap exists. The FX "
            "side is complete and is recorded in full; the cross-instrument answer is NOT "
            "MEASURED until a US500 IR exists on a window that can be matched to the FX one."
        )
    elif not measured_pairs:
        comparison_status = "NO MEASURED PAIRS"
        comparison_note = "U1's record was read but supplied no comparable IR/window pair."
    else:
        comparison_status = "MEASURED"
        comparison_note = "%d of %d pairs are comparable." % (len(measured_pairs), len(rows))

    record = {
        "unit": "U2",
        "wave": "WAVE_US500",
        "repo": _REPO,
        "generated": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "purpose": (
            "compare each of the six FX bots' information ratio against buy-and-hold with the same "
            "bot's information ratio on US500, naming the window each was measured on"
        ),
        "owns": ["tools/ir_by_instrument.py", "docs/IR_BY_INSTRUMENT.md", "out/wave_us500/U2.json"],
        "units": UNITS,
        "comparison_status": comparison_status,
        "comparison_note": comparison_note,
        "inputs": {
            "fx_ir": fx["path"],
            "fx_horizon": fx["horizon_path"],
            "fx_status": fx["status"],
            "fx_cost_bps": fx["cost_bps"],
            "us500": us["path"],
            "us500_status": us["status"],
            "us500_cost_bps": us["cost_bps"],
            "u1_progress": u1_progress,
            "crosscheck_findings": fx.get("crosscheck_findings", []),
        },
        "window_rule": {
            "rule": (
                "two IRs may be subtracted ONLY if their measurement windows are identical. A pair "
                "on different windows is reported NOT COMPARABLE with both windows named, and its "
                "gap is None. ir_gap() raises rather than returning a number for such a pair."
            ),
            "why": (
                "this programme has shipped the defect of comparing IRs from different windows "
                "five times; the guard is a raising function, not a note in a document."
            ),
            "averaging": "no bot's IR is averaged with another's, and no gap is averaged across bots",
        },
        "rows": rows,
        "summary": {
            "bots": len(rows),
            "measured_on_both_sides": len(measured_pairs),
            "comparable_pairs": len(comparable),
            "not_measured_on_us500": len([r for r in rows if r["us500"]["information_ratio_vs_buyhold"] is None]),
            "improved_on_us500": [r["bot"] for r in improved_rows],
            "improved_on_us500_and_still_negative": [
                r["bot"] for r in rows if r["still_negative_after_improvement"]
            ],
            "one_line_answer": (
                "BLOCKED: no US500 information ratio exists yet, so no bot can be said to improve "
                "or to get worse on that instrument."
                if comparison_status == "BLOCKED ON U1"
                else comparison_note
            ),
        },
        "not_done": [
            "No US500 information ratio: out/wave_us500/U1.json is absent (BLOCKED, not measured).",
            "No gap is computed for any bot; an absent measurement is not a zero.",
            "No bot runs here: this unit measures nothing new, it lays two existing measurements side by side.",
            "The six FX IRs are read at the %.3f bps measured cost recorded by A2; the instrument "
            "comparison does not re-price them." % (fx["cost_bps"] or 0.0),
        ],
        "no_performance_claim": (
            "This record compares recorded measurements. It promotes no bot, asserts no edge, and "
            "makes no promise about any result. The 14 bots stay withheld."
        ),
    }
    return record


# --------------------------------------------------------------------------- rendering
def render_table(record: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append("IR BY INSTRUMENT -- %s" % record["comparison_status"])
    lines.append(record["comparison_note"])
    lines.append("")
    header = "%-20s %14s %28s %14s %28s %11s" % (
        "bot",
        "IR on FX",
        "FX window",
        "IR on US500",
        "US500 window",
        "gap",
    )
    lines.append(header)
    lines.append("-" * len(header))
    for row in record["rows"]:
        fx, us = row["fx"], row["us500"]
        lines.append(
            "%-20s %14s %28s %14s %28s %11s"
            % (
                row["bot"],
                _fmt_ir(fx["information_ratio_vs_buyhold"]),
                fx["window"] or "NOT MEASURED",
                _fmt_ir(us["information_ratio_vs_buyhold"]),
                us["window"] or "NOT MEASURED",
                "n/a" if row["gap_us500_minus_fx"] is None else "%+.4f" % row["gap_us500_minus_fx"],
            )
        )
        lines.append("    %s" % row["comparability"]["verdict"])
        if row["comparability"].get("reason"):
            lines.append("    %s" % row["comparability"]["reason"])
        if row["comparability"].get("cost_basis_confound"):
            lines.append("    CONFOUND: %s" % row["comparability"]["cost_basis_confound"])
        if row["comparability"].get("granularity_caveat"):
            lines.append("    CAVEAT: %s" % row["comparability"]["granularity_caveat"])
    lines.append("")
    lines.append("improved on US500: %s" % (record["summary"]["improved_on_us500"] or "NONE NAMED -- no gaps exist"))
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--print", dest="print_only", action="store_true", help="table to stdout only")
    parser.add_argument("--us500", default=US500_RECORD, help="path to U1's record")
    parser.add_argument("--out", default=DEFAULT_OUT, help="path to write U2.json")
    args = parser.parse_args(argv)

    record = build_record(args.us500)
    print(render_table(record))

    if args.print_only:
        return 0

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(record, fh, indent=1, sort_keys=True)
        fh.write("\n")
    print("\nwrote %s" % os.path.relpath(args.out, _REPO))
    return 0


if __name__ == "__main__":
    sys.exit(main())
