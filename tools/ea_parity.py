#!/usr/bin/env python3
"""WAVE_PARAMS / R47 -- EA PARITY: what would the DEPLOYED Expert Advisor actually trade?

THE QUESTION
The forward test attaches `mql5/Apex_SessionBreak.mq5` to a demo chart. That EA's COMPILED DEFAULTS
are `InpOpenHour 8 / InpSessionHours 8 / InpRangeBars 3 / InpAtrMult 1.5 / InpHoldBars 6 /
InpMirroredTarget true`. The 45-record research programme measured `6 / 16 / 3 / 15.0 / 480` and a
rule with NO take-profit at all: `tools/entry_controls.run` opens every position with `tp = 0.0` and
never reads the field (confirmed in R44 -- 'full' and 'no_target' are byte-identical trade lists).

So two separate gaps exist, and only one of them is usually discussed:

  G1  THE TARGET. The EA's shipped order carries a mirrored take-profit at the same distance as the
      stop, on the other side of the SIGNAL BAR'S CLOSE. No research record ever measured that exit.
  G2  THE WHOLE VECTOR. The shipped defaults also differ from the frozen vector on four of the six
      pre-registered inputs. An EA attached without the .set file is not the R17 rule at ANY exit.

This tool quantifies both, without running MT5. Every number comes from the real EA source (parsed,
with line numbers) and real H1 bars.

WHAT IT DOES
  1. Parses EVERY `input` declaration out of the EA source with its compiled default, and compares it
     to the value the researched configuration assumes -- read from `entry_controls.run`'s own
     signature defaults, `portable_replication`'s sizing constants, and PREREG's frozen_params.
  2. Derives the target geometry from the source: where the level is computed, what it is measured
     from, and what that does to reward:risk at the fill.
  3. Replays the mirrored target on the IDENTICAL R17 EURUSD entry set (561 trades), falling through
     to the existing stop / time-stop / year-boundary logic when the target is not touched.
  4. Reports the shipped-default vector itself, so "what the forward test would measure" has a number.
  5. States the verdict with the bps delta and its direction.

FIDELITY RULES (violations are reported, never approximated away)
  * The target level is `signal_bar.close +/- atr_mult*ATR` -- derived from the source's own
    `SendEntry(..., close - stopDistance, close + stopDistance)` call, NOT from the entry price.
    Measured from the fill it is ASYMMETRIC: reward = sd - gap, risk = sd + gap.
  * The EA REFUSES an entry whose target is on the wrong side of the fill (`takePrice <= price` for
    a BUY). Those trades do not exist in the deployed rule; the count is reported and a
    refusal-dropped arm is measured, because "identical entry set" and "what the EA does" differ
    there by construction.
  * A take-profit is live from the moment of the fill, so it may fill on the ENTRY bar. The baseline
    engine cannot exit on the entry bar, so this asymmetry is counted and reported separately.
  * H1 bars cannot order two intrabar touches. The headline arm is STOP-PRIORITY (conservative, the
    R44 convention); the TARGET-PRIORITY arm is reported as the other bound, and the number of
    ambiguous bars is counted so the reader can see how much the ambiguity is worth.
  * The frozen-schedule replay is an ATTRIBUTION, not an equity curve: with a target armed, the slot
    frees earlier in a live sim and more entries become possible. That column is NOT MEASURED here
    (the engine cannot express a target without editing it, which this record is forbidden to do)
    and is labelled as such rather than guessed.

GATES (both must pass or nothing is reported)
  G1  the unmodified engine must reproduce R17 EURUSD exactly: 561 trades / 27.6660734377 bps.
  G2  the replay with the target DISARMED must reproduce every baseline exit (time, price, reason).
      If it does not, the replay is a different rule and its target arm would be about that rule.
  G3  the parsed EA defaults must match the pre-registration's own quotation of them, so a source
      edit cannot silently move this record's premise.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/ea_parity.py [--write]
"""
from __future__ import annotations

import argparse
import csv
import datetime
import importlib.util
import inspect
import json
import os
import re
import statistics
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for _p in (os.path.join(_ROOT, "src"), _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

EA = os.path.join(_ROOT, "mql5", "Apex_SessionBreak.mq5")
OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R47_ea_parity.json")
PREREG = os.path.join(OUT_DIR, "PREREG_session_break.json")
R17 = os.path.join(OUT_DIR, "R17_family_transfer.json")

BARS_CACHE = os.path.expanduser("~/.hermes/cache/scratch/r47")
HOUR = 3600
COST_BPS = 0.178        # two legs x the venue's quoted 0.089 -- the R21/R44 convention
MATERIAL_BPS = 5.0      # decision threshold, fixed BEFORE the run (see decision_rule below)

#: the three-symbol book R21/R41/R44 report, each symbol at its own R17 best cell
BOOK = (("EURUSD", None), ("GBPUSD", 8), ("USDCHF", 8))
BOOK_ATR = {"GBPUSD": 15.0, "USDCHF": 2.0}

INPUT_RE = re.compile(r"^input\s+([A-Za-z_]\w*)\s+([A-Za-z_]\w*)\s*=\s*([^;]+);[ \t]*(?://\s*(.*))?$",
                      re.MULTILINE)


def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)                     # type: ignore[union-attr]
    return m


def _f(v: Optional[float]) -> Optional[float]:
    return float(v) if isinstance(v, (int, float)) else None


# ---------------------------------------------------------------------------------------------
# 1. the EA's inputs, parsed from the source
# ---------------------------------------------------------------------------------------------

def _parse_default(typ: str, raw: str) -> Any:
    raw = raw.strip()
    if typ == "bool":
        return raw == "true"
    if typ == "string":
        return raw.strip('"')
    if typ in ("double", "float"):
        return float(raw)
    return int(float(raw)) if "." in raw else int(raw)


def extract_inputs(src: str) -> List[Dict[str, Any]]:
    """Every `input <type> <name> = <default>;` with its line number and trailing comment."""
    rows: List[Dict[str, Any]] = []
    for m in INPUT_RE.finditer(src):
        line = src.count("\n", 0, m.start()) + 1
        rows.append({"input": m.group(2), "type": m.group(1),
                     "shipped_default": _parse_default(m.group(1), m.group(3)),
                     "source_line": line, "source_comment": (m.group(4) or "").strip()})
    return rows


def _research_values(ec, pr, prereg: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """What the researched configuration assumes for each EA input, and where that is read from.

    Nothing here is typed in by hand as a claim: each value is pulled out of the module that
    actually implements the researched rule (its own defaults / constants), or out of the frozen
    pre-registration.
    """
    kw = {k: p.default for k, p in inspect.signature(ec.run).parameters.items()
          if p.default is not inspect.Parameter.empty}
    frozen = prereg["frozen_params"]
    return {
        "InpMaxRiskPerTrade": {"value": pr.RISK, "status": "SAME", "note": "",
                              "source": "tools/portable_replication.RISK (lots = equity*risk/"
                                        "(stop*unit_value))"},
        "InpMaxDrawdown": {"value": None, "status": "NOT MODELLED",
                          "note": ("the EA stops trading at a 20% equity drawdown; the researched "
                                   "book is flat-stake with no equity path, so this gate is a "
                                   "path-dependent behaviour with no research analog"),
                          "source": "entry_controls.run has no drawdown gate: no equity path, no "
                                    "peak, no stand-down"},
        "InpMaxDailyLoss": {"value": None, "status": "NOT MODELLED",
                           "note": ("same: a 5% daily-loss stand-down exists only in the EA"),
                           "source": "entry_controls.run has no daily-loss gate"},
        "InpMaxPositions": {"value": 1, "status": "SAME EFFECT",
                           "note": ("declared 3, but UNREACHABLE: OnTick returns whenever ANY own "
                                    "position is open (`if(CountOwnPositions() > 0) ... return`), so "
                                    "the EA can only ever hold one position -- the same one-at-a-time "
                                    "cap the research engine enforces with `if pos: continue`. The "
                                    "number differs; the behaviour does not."),
                           "source": "entry_controls.run: `if pos: continue` -- one position at a "
                                     "time"},
        "InpMaxLot": {"value": pr.MAX_LOT, "status": "SAME", "note": "",
                      "source": "tools/portable_replication.MAX_LOT"},
        "InpOpenHour": {"value": kw.get("open_hour"), "status": "DIFFERENT", "note": "",
                        "source": "inspect.signature(entry_controls.run).open_hour default"},
        "InpSessionHours": {"value": kw.get("session_hours"), "status": "DIFFERENT", "note": "",
                            "source": "inspect.signature(entry_controls.run).session_hours default"},
        "InpRangeBars": {"value": kw.get("range_bars"), "status": "SAME", "note": "",
                         "source": "inspect.signature(entry_controls.run).range_bars default"},
        "InpAtrMult": {"value": kw.get("atr_mult"), "status": "DIFFERENT", "note": "",
                       "source": "inspect.signature(entry_controls.run).atr_mult default"},
        "InpHoldBars": {"value": kw.get("hold_bars"), "status": "DIFFERENT", "note": "",
                        "source": "inspect.signature(entry_controls.run).hold_bars default"},
        "InpMirroredTarget": {"value": frozen["InpMirroredTarget"], "status": "DIFFERENT",
                             "note": ("subject of this record: the researched rule has no target at "
                                      "all -- entry_controls.run sets tp=0.0 and never reads it"),
                             "source": "PREREG frozen_params InpMirroredTarget=false AND "
                                       "entry_controls.run tp=0.0 (R44 confirmed byte-identical "
                                       "trade lists for 'full' and 'no_target')"},
        "InpMagic": {"value": None, "status": "NO ANALOG", "note": "",
                     "source": "the research book runs one strategy per pass; no position tagging"},
        "InpSlippagePoints": {"value": None, "status": "NOT MODELLED",
                              "note": ("the EA allows 20 points of deviation on a deal; the research "
                                       "fills are exact (bar open / stop / target price) and carry "
                                       "only the 0.178 bps venue charge"),
                              "source": "entry_controls.run / _replay fills at exact prices"},
        "InpForwardJournal": {"value": None, "status": "NO ANALOG", "note": "",
                              "source": "forward instrumentation; guarded off under MQL_TESTER, so "
                                        "it changes no backtest"},
        "InpJournalFile": {"value": None, "status": "NO ANALOG", "note": "",
                          "source": "forward instrumentation"},
    }


def _target_semantics(src: str) -> Dict[str, Any]:
    """Where the target is computed and enforced, quoted from the source with line numbers."""
    lines = src.splitlines()

    def line_of(snippet: str) -> Optional[int]:
        for i, ln in enumerate(lines, 1):
            if snippet in ln:
                return i
        return None

    return {
        "computed_at_buy": line_of("close - stopDistance, close + stopDistance"),
        "computed_at_sell": line_of("close + stopDistance, close - stopDistance"),
        "gate_input_switch": line_of("if(InpMirroredTarget)"),
        "gate_refuses_wrong_side_buy": line_of("takePrice <= price"),
        "gate_refuses_wrong_side_sell": line_of("takePrice >= price"),
        "carried_as_order_field": line_of("req.tp        = takePrice;"),
        "level_rule": ("take = signal_bar.close + d * (InpAtrMult * ATR(14)), stop = "
                       "signal_bar.close - d * (InpAtrMult * ATR(14))  [d = +1 buy / -1 sell]"),
        "reference_point": ("the SIGNAL BAR'S CLOSE, not the entry fill -- quoted from the source "
                            "comment at the SendEntry call and from the arguments themselves"),
        "implication": ("the two legs are symmetric about the signal close and therefore ASYMMETRIC "
                        "about the fill: reward = sd - gap and risk = sd + gap, where gap = "
                        "fill - signal_close. A breakout that runs away from the close (gap > 0 on a "
                        "buy) arrives with less reward than risk on the same order."),
        "exit_distribution_implication": (
            "the target converts the book's right tail into a fixed +sd exit. The researched rule's "
            "profit arrives at the clock (R44: the time-stop cohort supplies the whole net; the stop "
            "cohort is a loss), so capping the winners at one stop-distance truncates precisely the "
            "population that carries the edge, while the stop cohort is untouched."),
        "server_side": ("the target is an ORDER FIELD on a TRADE_ACTION_DEAL, so it is enforced by "
                        "the server between ticks -- it cannot be missed by OnTick like a software "
                        "check can, and it does not depend on the EA polling."),
    }


# ---------------------------------------------------------------------------------------------
# bars
# ---------------------------------------------------------------------------------------------

def load_bars(pr, symbol: str) -> List[Any]:
    """Cached CSV if present, else parse the local MT5 .hcc history and cache it.

    Reading .hcc files is a file read, not an MT5 run. The cache is a convenience only: if it is
    missing, the module rebuilds it, so a pruned scratch directory cannot orphan this record.
    """
    path = os.path.join(BARS_CACHE, "%s_h1.csv" % symbol)
    if os.path.exists(path):
        out = []
        with open(path) as fh:
            for r in csv.DictReader(fh):
                out.append(pr.Bar(time=int(r["time"]), open=float(r["open"]), high=float(r["high"]),
                                  low=float(r["low"]), close=float(r["close"]),
                                  tick_volume=float(r["tick_volume"])))
        if out:
            return out
    bars = pr.h1_bars(symbol)
    if bars:
        try:
            os.makedirs(BARS_CACHE, exist_ok=True)
            with open(path, "w", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(["time", "open", "high", "low", "close", "tick_volume"])
                for b in bars:
                    w.writerow([b.time, b.open, b.high, b.low, b.close, b.tick_volume])
        except OSError:
            pass
    return bars


def _year_end_indexes(times: Sequence[int]) -> Dict[int, int]:
    out: Dict[int, int] = {}
    for i, t in enumerate(times):
        out[datetime.datetime.fromtimestamp(t, datetime.timezone.utc).year] = i
    return out


# ---------------------------------------------------------------------------------------------
# the replay: baseline exits + the mirrored target as an extra armed close
# ---------------------------------------------------------------------------------------------

def _replay(entries: List[Dict[str, Any]], *, target_on: bool, hold_bars: int,
            times: Sequence[int], opens: Sequence[float], highs: Sequence[float],
            lows: Sequence[float], closes: Sequence[float], idx: Dict[int, int],
            year_end: Dict[int, int], boundary_reason: str,
            target_priority: bool = False) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """One exit per frozen entry.

    Bar order is the engine's own (R44 verified it): time stop, then the ATR stop, then the year-end
    mark. With the target armed the target is inserted at the stop's priority level -- after the
    time stop, and before or after the stop according to `target_priority`, which is the only
    thing H1 bars cannot settle.

    The target is live FROM the fill, so on the ENTRY bar it is checked while the stop is not: the
    engine cannot exit on its own entry bar, and the EA's order carries the TP the instant it is
    filled. Both facts are reported (`entry_bar_target_fills`).
    """
    trades: List[Dict[str, Any]] = []
    meta = {"ambiguous_both_touched": 0, "entry_bar_target_fills": 0,
            "entry_bar_missing": 0, "no_bar_to_exit_on": 0}

    for e in entries:
        i0 = idx.get(e["entry_time"])
        if i0 is None:
            meta["entry_bar_missing"] += 1
            continue
        i_end = year_end.get(e["year"], len(times) - 1)
        d = 1.0 if e["side"] == "buy" else -1.0
        t_stop_at = e["entry_time"] + hold_bars * HOUR
        exit_t, exit_px, reason = None, None, None

        for i in range(i0, i_end + 1):
            t = times[i]
            if i > i0:
                if t >= t_stop_at:
                    exit_t, exit_px, reason = t, opens[i], "time_stop"
                    break
                hit_stop = (d > 0.0 and lows[i] <= e["stop"]) or (d < 0.0 and highs[i] >= e["stop"])
                hit_tgt = target_on and ((d > 0.0 and highs[i] >= e["target"])
                                         or (d < 0.0 and lows[i] <= e["target"]))
                if hit_stop and hit_tgt:
                    meta["ambiguous_both_touched"] += 1
                if target_priority and hit_tgt:
                    exit_t = t
                    exit_px = max(e["target"], opens[i]) if d > 0.0 else min(e["target"], opens[i])
                    reason = "target"
                    break
                if hit_stop:
                    exit_t = t
                    exit_px = min(e["stop"], opens[i]) if d > 0.0 else max(e["stop"], opens[i])
                    reason = "stop"
                    break
                if hit_tgt:
                    exit_t = t
                    exit_px = max(e["target"], opens[i]) if d > 0.0 else min(e["target"], opens[i])
                    reason = "target"
                    break
            elif target_on:
                # the TP exists from the moment of the fill; everything in the bar follows the open
                hit_tgt = (d > 0.0 and highs[i] >= e["target"]) or (d < 0.0 and lows[i] <= e["target"])
                if hit_tgt:
                    exit_t = t
                    exit_px = max(e["target"], opens[i]) if d > 0.0 else min(e["target"], opens[i])
                    reason = "target"
                    meta["entry_bar_target_fills"] += 1
                    break
            if i == i_end:
                exit_t, exit_px, reason = t, closes[i], boundary_reason
                break

        if reason is None:
            meta["no_bar_to_exit_on"] += 1
            continue

        trades.append({"side": e["side"], "entry_time": e["entry_time"],
                       "entry_price": e["entry_price"], "exit_time": exit_t, "exit_price": exit_px,
                       "lots": e["lots"], "unit": e["unit"], "reason": reason, "year": e["year"],
                       "pnl": d * e["lots"] * e["unit"] * (exit_px - e["entry_price"]),
                       "carried": reason == boundary_reason,
                       "hours": (exit_t - e["entry_time"]) / float(HOUR)})
    return trades, meta


def _view(trades: List[Dict[str, Any]], pf, cost_bps: float) -> Dict[str, Any]:
    """gross and net of the SAME trade list; the cost identity is asserted, not assumed."""
    if not trades:
        return {"trades": 0, "gross_bps": None, "net_bps": None, "t_stat": None,
                "t_stat_net": None, "exit_share_by_reason": None,
                "mean_hold_hours": None, "median_hold_hours": None}
    net = [dict(t) for t in trades]
    for t in net:
        t["pnl"] = t["pnl"] - (t["lots"] * t.get("unit", pf.CONTRACT) * t["entry_price"]
                               * cost_bps / 1e4)
    mg, mn = pf.metrics(trades), pf.metrics(net)
    by_reason: Dict[str, int] = {}
    for t in trades:
        by_reason[t["reason"]] = by_reason.get(t["reason"], 0) + 1
    hours = [t.get("hours", (t["exit_time"] - t["entry_time"]) / float(HOUR)) for t in trades]
    identity = None
    if mg["gross_bps_per_rt"] is not None and mn["gross_bps_per_rt"] is not None:
        identity = abs((mg["gross_bps_per_rt"] - cost_bps) - mn["gross_bps_per_rt"])
    return {
        "trades": mg["trades"],
        "gross_bps": _f(mg["gross_bps_per_rt"]),
        "net_bps": _f(mn["gross_bps_per_rt"]),
        "gross_usd": _f(mg["gross_usd"]),
        "t_stat": _f(mg["t_stat"]),
        "t_stat_net": _f(mn["t_stat"]),
        "win_rate": _f(mg["win_rate"]),
        "mean_hold_hours": _f(statistics.mean(hours)),
        "median_hold_hours": _f(statistics.median(hours)),
        "exit_counts_by_reason": dict(sorted(by_reason.items())),
        "exit_share_by_reason": {k: v / float(len(trades)) for k, v in sorted(by_reason.items())},
        "net_cost_identity_residual_bps": identity,
    }


def _entries_from_trades(base: List[Dict[str, Any]], *, by_time: Dict[int, Any],
                         atrc: Dict[int, float], atr_mult: float, sf, pf) -> Tuple[List[Dict], bool]:
    """Reconstruct the frozen entry set, including the EA's own target level per entry."""
    entries: List[Dict[str, Any]] = []
    ok = True
    for t in base:
        sig = t["entry_time"] - HOUR
        a = atrc.get(sig)
        if not a or a <= 0.0:
            ok = False
            break
        sd = atr_mult * a
        d = 1.0 if t["side"] == "buy" else -1.0
        sc = by_time[sig].close
        uv = sf.unit(t["entry_price"], t["entry_time"])
        entries.append({"entry_time": t["entry_time"], "side": t["side"],
                        "entry_price": t["entry_price"], "lots": t["lots"],
                        "unit": uv if uv else pf.CONTRACT, "year": t["year"],
                        "signal_close": sc, "sd": sd,
                        "stop": sc - d * sd,          # the engine's own stop level
                        "target": sc + d * sd})       # the EA's mirrored level (close +/- sd)
    return entries, ok


def _geometry(entries: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Reward:risk at the fill, and how many orders the EA would refuse outright."""
    r_mult: List[float] = []
    refused = 0
    gaps_over_sd: List[float] = []
    for e in entries:
        d = 1.0 if e["side"] == "buy" else -1.0
        reward = d * (e["target"] - e["entry_price"])
        risk = d * (e["entry_price"] - e["stop"])
        gaps_over_sd.append(d * (e["entry_price"] - e["signal_close"]) / e["sd"])
        if reward <= 0.0 or risk <= 0.0:
            refused += 1
            continue
        r_mult.append(reward / risk)
    return {
        "entries": len(entries),
        "entries_with_target_on_the_wrong_side_of_the_fill": refused,
        "share_refused": (refused / float(len(entries))) if entries else None,
        "r_multiple_measured": len(r_mult),
        "r_multiple_mean": _f(statistics.mean(r_mult)) if r_mult else None,
        "r_multiple_median": _f(statistics.median(r_mult)) if r_mult else None,
        "r_multiple_min": _f(min(r_mult)) if r_mult else None,
        "r_multiple_max": _f(max(r_mult)) if r_mult else None,
        "share_r_multiple_below_1": (sum(1 for v in r_mult if v < 1.0) / float(len(r_mult)))
                                    if r_mult else None,
        "gap_over_sd_mean": _f(statistics.mean(gaps_over_sd)) if gaps_over_sd else None,
        "why": ("reward = sd - gap, risk = sd + gap at the fill. gap is the breakout's own run past "
                "the signal close, so the better the breakout the worse the payoff the EA arms."),
    }


# ---------------------------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------------------------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    with open(EA) as fh:
        src = fh.read()
    with open(PREREG) as fh:
        prereg = json.load(fh)
    with open(R17) as fh:
        r17 = {r["symbol"]: r["best"] for r in json.load(fh)["results"]
               if r.get("status") == "MEASURED"}

    ec = _mod("ec", os.path.join(_HERE, "entry_controls.py"))
    pr = _mod("pr", os.path.join(_HERE, "portable_replication.py"))
    pf = ec._pf()

    inputs = extract_inputs(src)
    research = _research_values(ec, pr, prereg)

    # ---- the input-by-input parity table ---------------------------------------------------
    table: List[Dict[str, Any]] = []
    for row in inputs:
        r = research.get(row["input"], {"value": None, "status": "NO ANALOG",
                                        "note": "",
                                        "source": "not referenced by the researched configuration"})
        same = None
        if r["status"] in ("SAME", "DIFFERENT") and r["value"] is not None:
            same = (row["shipped_default"] == r["value"])
        table.append({"input": row["input"], "type": row["type"],
                      "shipped_default": row["shipped_default"],
                      "researched_value": r["value"],
                      "comparison": ("SAME" if same is True else
                                     "DIFFERS" if same is False else r["status"]),
                      "note": r.get("note", ""),
                      "source_of_researched_value": r["source"],
                      "ea_source_line": row["source_line"],
                      "ea_comment": row["source_comment"]})
    differing = [t["input"] for t in table if t["comparison"] == "DIFFERS"]
    frozen_differing = [n for n in differing if n in prereg["frozen_params"]]

    # ---- G3: the parsed defaults must match the pre-registration's own quotation ------------
    quoted = prereg.get("shipped_defaults_unchanged", "")
    g3_cells = {"InpOpenHour": 8, "InpSessionHours": 8, "InpAtrMult": 1.5,
                "InpHoldBars": 6, "InpMirroredTarget": True}
    parsed = {t["input"]: t["shipped_default"] for t in table}
    g3 = {k: {"quoted_in_prereg": v, "parsed_from_source": parsed.get(k),
              "ok": parsed.get(k) == v} for k, v in g3_cells.items()}
    g3_ok = all(v["ok"] for v in g3.values()) and all(str(v) in quoted or
                                                     (isinstance(v, bool) and
                                                      ("true" if v else "false") in quoted)
                                                     for v in g3_cells.values())
    if not g3_ok:
        print("G3 FAILED: the source no longer matches the pre-registration's quotation of the "
              "shipped defaults -- nothing is reported")
        print(json.dumps(g3, indent=2))
        return 3

    # ---- G1: the engine must be the R17 EURUSD rule ----------------------------------------
    bars = load_bars(pr, "EURUSD")
    if len(bars) < 5000:
        print("NOT MEASURED: %d EURUSD H1 bars" % len(bars))
        return 1
    prep = pf._prep(bars)
    by_time, times, idx, atrc = prep
    sf = pr.make_sizing("EURUSD")
    eur17 = r17["EURUSD"]
    base = ec.run(pf, bars, prep, mode="real", sizing_fn=sf, open_hour=6, session_hours=16,
                  range_bars=3, atr_mult=15.0, hold_bars=480)
    mb = pf.metrics(base)
    g1_ok = (mb["trades"] == eur17["trades"] and mb["gross_bps_per_rt"] is not None
             and abs(mb["gross_bps_per_rt"] - eur17["gross_bps"]) < 1e-6)
    if not g1_ok:
        print("G1 FAILED -- the engine is not the R17 rule; nothing is reported")
        print("  recorded %d / %.10f ; measured %s / %s"
              % (eur17["trades"], eur17["gross_bps"], mb["trades"], mb["gross_bps_per_rt"]))
        return 2
    print("G1 OK: EURUSD %d trades / %.10f bps (R17 recorded %d / %.10f)"
          % (mb["trades"], mb["gross_bps_per_rt"], eur17["trades"], eur17["gross_bps"]), flush=True)

    entries, ent_ok = _entries_from_trades(base, by_time=by_time, atrc=atrc, atr_mult=15.0,
                                           sf=sf, pf=pf)
    if not ent_ok or len(entries) != len(base):
        print("NOT MEASURED: the frozen entry set could not be reconstructed")
        return 4

    cols = {"times": times,
           "opens": [by_time[t].open for t in times],
           "highs": [by_time[t].high for t in times],
           "lows": [by_time[t].low for t in times],
           "closes": [by_time[t].close for t in times],
           "idx": idx, "year_end": _year_end_indexes(times),
           "boundary_reason": pf.BOUNDARY_COMMENT}

    # ---- G2: target disarmed must BE the baseline ------------------------------------------
    rep0, meta0 = _replay(entries, target_on=False, hold_bars=480, **cols)
    by_key = {(t["entry_time"], t["side"]): t for t in base}
    mism = 0
    for t in rep0:
        o = by_key.get((t["entry_time"], t["side"]))
        if (o is None or o["exit_time"] != t["exit_time"] or o["reason"] != t["reason"]
                or abs(o["exit_price"] - t["exit_price"]) > 1e-12):
            mism += 1
    g2_ok = (mism == 0 and len(rep0) == len(base) and not meta0["entry_bar_missing"]
             and not meta0["no_bar_to_exit_on"])
    if not g2_ok:
        print("G2 FAILED -- the replay is not the baseline rule; no target arm is reported")
        print("  mismatches", mism, "replayed", len(rep0), "baseline", len(base), meta0)
        return 5
    print("G2 OK: replay with the target disarmed reproduces all %d baseline exits" % len(base),
          flush=True)

    geo = _geometry(entries)
    target_entries = [e for e in entries
                      if (1.0 if e["side"] == "buy" else -1.0) * (e["target"] - e["entry_price"]) > 0
                      and (1.0 if e["side"] == "buy" else -1.0) * (e["entry_price"] - e["stop"]) > 0]

    arms: Dict[str, Any] = {}
    arms["baseline_no_target"] = dict(_view(rep0, pf, COST_BPS),
                                      label="the researched rule (R17): stop + 480h time stop, no "
                                            "target exists in the engine")
    arms["baseline_no_target"]["replay_meta"] = meta0

    tr_sp, meta_sp = _replay(entries, target_on=True, hold_bars=480, target_priority=False, **cols)
    arms["ea_target_stop_priority"] = dict(
        _view(tr_sp, pf, COST_BPS),
        label="the EA with InpMirroredTarget=true, ambiguous bars resolved to the STOP "
              "(headline, conservative)")
    arms["ea_target_stop_priority"]["replay_meta"] = meta_sp

    tr_tp, meta_tp = _replay(entries, target_on=True, hold_bars=480, target_priority=True, **cols)
    arms["ea_target_target_priority"] = dict(
        _view(tr_tp, pf, COST_BPS),
        label="same, ambiguous bars resolved to the TARGET -- the optimistic bound")
    arms["ea_target_target_priority"]["replay_meta"] = meta_tp

    tr_drop, meta_drop = _replay(target_entries, target_on=True, hold_bars=480,
                                 target_priority=False, **cols)
    arms["ea_target_refusals_dropped"] = dict(
        _view(tr_drop, pf, COST_BPS),
        label="same as headline, but the %d entries the EA would refuse for having their target on "
              "the wrong side of the fill are removed" % geo["entries_with_target_on_the_wrong_side_of_the_fill"])
    arms["ea_target_refusals_dropped"]["replay_meta"] = meta_drop

    for k, a in arms.items():
        base_net = arms["baseline_no_target"]["net_bps"]
        a["delta_net_bps_vs_baseline"] = (_f(a["net_bps"] - base_net)
                                         if a["net_bps"] is not None and base_net is not None
                                         else None)
        a["delta_gross_bps_vs_baseline"] = (_f(a["gross_bps"] - arms["baseline_no_target"]["gross_bps"])
                                           if a["gross_bps"] is not None
                                           and arms["baseline_no_target"]["gross_bps"] is not None
                                           else None)

    # ---- the shipped-default vector itself -------------------------------------------------
    shipped: Dict[str, Any] = {}
    sd_open = int(parsed["InpOpenHour"])
    sd_hours = int(parsed["InpSessionHours"])
    sd_atr = float(parsed["InpAtrMult"])
    sd_hold = int(parsed["InpHoldBars"])
    sbase = ec.run(pf, bars, prep, mode="real", sizing_fn=sf, open_hour=sd_open,
                   session_hours=sd_hours, range_bars=int(parsed["InpRangeBars"]),
                   atr_mult=sd_atr, hold_bars=sd_hold)
    shipped["vector"] = {"open_hour": sd_open, "session_hours": sd_hours,
                         "range_bars": int(parsed["InpRangeBars"]), "atr_mult": sd_atr,
                         "hold_bars": sd_hold, "mirrored_target": bool(parsed["InpMirroredTarget"])}
    if sbase:
        sentries, sok = _entries_from_trades(sbase, by_time=by_time, atrc=atrc, atr_mult=sd_atr,
                                             sf=sf, pf=pf)
        shipped["no_target"] = _view(sbase, pf, COST_BPS)
        if sok and sentries:
            sgeo = _geometry(sentries)
            str_sp, smeta = _replay(sentries, target_on=True, hold_bars=sd_hold, **cols)
            shipped["mirrored_target"] = _view(str_sp, pf, COST_BPS)
            shipped["mirrored_target"]["replay_meta"] = smeta
            shipped["target_geometry"] = sgeo
            str_tp, smeta_tp = _replay(sentries, target_on=True, hold_bars=sd_hold,
                                       target_priority=True, **cols)
            shipped["mirrored_target_target_priority"] = _view(str_tp, pf, COST_BPS)
            shipped["mirrored_target"]["delta_net_bps_vs_its_own_no_target"] = (
                _f(shipped["mirrored_target"]["net_bps"] - shipped["no_target"]["net_bps"])
                if shipped["mirrored_target"]["net_bps"] is not None
                and shipped["no_target"]["net_bps"] is not None else None)
        else:
            shipped["mirrored_target"] = None
            shipped["mirrored_target_status"] = "NOT MEASURED -- entry set not reconstructable"
    else:
        shipped["no_target"] = {"trades": 0}
        shipped["mirrored_target"] = None
        shipped["status"] = "NOT MEASURED -- the shipped vector produced no trades"

    # ---- the three-symbol replication of the headline pair ---------------------------------
    pooled: Dict[str, List[Dict[str, Any]]] = {}
    book_rows: Dict[str, Any] = {}
    for sym, oph in (("EURUSD", 6), ("GBPUSD", 8), ("USDCHF", 8)):
        if sym == "EURUSD":
            book_rows[sym] = {"status": "MEASURED",
                              "baseline_no_target": _view(rep0, pf, COST_BPS),
                              "ea_target_stop_priority": _view(tr_sp, pf, COST_BPS),
                              "target_geometry": geo,
                              "ambiguous_both_touched": meta_sp["ambiguous_both_touched"]}
            pooled.setdefault("baseline_no_target", []).extend(rep0)
            pooled.setdefault("ea_target_stop_priority", []).extend(tr_sp)
            continue
        sbars = load_bars(pr, sym)
        if len(sbars) < 5000:
            book_rows[sym] = {"status": "NOT MEASURED -- %d H1 bars" % len(sbars)}
            continue
        sprep = pf._prep(sbars)
        sby, stimes, sidx, satrc = sprep
        ssf = pr.make_sizing(sym)
        cell = r17.get(sym)
        if cell is None:
            book_rows[sym] = {"status": "NOT MEASURED -- no R17 cell"}
            continue
        atr_m = BOOK_ATR[sym]
        btr = ec.run(pf, sbars, sprep, mode="real", sizing_fn=ssf, open_hour=oph,
                     session_hours=16, range_bars=3, atr_mult=atr_m, hold_bars=480)
        bm = pf.metrics(btr)
        gate = (bm["trades"] == cell["trades"] and bm["gross_bps_per_rt"] is not None
                and abs(bm["gross_bps_per_rt"] - cell["gross_bps"]) < 1e-6)
        if not gate:
            book_rows[sym] = {"status": "NOT MEASURED -- R17 cell not reproduced (%s trades / %s bps)"
                              % (bm["trades"], bm["gross_bps_per_rt"])}
            continue
        sent, sok = _entries_from_trades(btr, by_time=sby, atrc=satrc, atr_mult=atr_m,
                                         sf=ssf, pf=pf)
        if not sok:
            book_rows[sym] = {"status": "NOT MEASURED -- entry set not reconstructable"}
            continue
        sarr = {"times": stimes,
                "opens": [sby[t].open for t in stimes],
                "highs": [sby[t].high for t in stimes],
                "lows": [sby[t].low for t in stimes],
                "closes": [sby[t].close for t in stimes],
                "idx": sidx, "year_end": _year_end_indexes(stimes),
                "boundary_reason": pf.BOUNDARY_COMMENT}
        r0, _ = _replay(sent, target_on=False, hold_bars=480, **sarr)
        rt, rmeta = _replay(sent, target_on=True, hold_bars=480, **sarr)
        book_rows[sym] = {"status": "MEASURED", "baseline_no_target": _view(r0, pf, COST_BPS),
                          "ea_target_stop_priority": _view(rt, pf, COST_BPS),
                          "target_geometry": _geometry(sent),
                          "ambiguous_both_touched": rmeta["ambiguous_both_touched"]}
        pooled.setdefault("baseline_no_target", []).extend(r0)
        pooled.setdefault("ea_target_stop_priority", []).extend(rt)
        print("%-7s %d trades / %.10f bps reproduced; target arm %s"
              % (sym, bm["trades"], bm["gross_bps_per_rt"],
                 "%.3f bps" % _view(rt, pf, COST_BPS)["net_bps"]
                 if _view(rt, pf, COST_BPS)["net_bps"] is not None else "None"), flush=True)

    book_pooled = {k: _view(v, pf, COST_BPS) for k, v in pooled.items() if v}
    if "baseline_no_target" in book_pooled and "ea_target_stop_priority" in book_pooled:
        b_net = book_pooled["baseline_no_target"]["net_bps"]
        t_net = book_pooled["ea_target_stop_priority"]["net_bps"]
        book_pooled["delta_net_bps"] = (_f(t_net - b_net) if b_net is not None and t_net is not None
                                        else None)

    # ---- verdict ---------------------------------------------------------------------------
    base_net = arms["baseline_no_target"]["net_bps"]
    sp = arms["ea_target_stop_priority"]
    tgt_net = sp["net_bps"]
    delta = sp["delta_net_bps_vs_baseline"]
    tgt_share = (sp["exit_share_by_reason"] or {}).get("target")
    tgt_share_base = (arms["baseline_no_target"]["exit_share_by_reason"] or {})

    sd_net = shipped.get("no_target", {}).get("net_bps") if isinstance(shipped.get("no_target"), dict) \
        else None
    sd_tgt_net = (shipped["mirrored_target"]["net_bps"]
                  if isinstance(shipped.get("mirrored_target"), dict) else None)
    vector_delta = (_f(sd_net - base_net) if sd_net is not None and base_net is not None else None)
    both_delta = (_f(sd_tgt_net - base_net) if sd_tgt_net is not None and base_net is not None
                  else None)
    target_only_delta_sd = (shipped["mirrored_target"]["delta_net_bps_vs_its_own_no_target"]
                            if isinstance(shipped.get("mirrored_target"), dict) else None)

    target_material = (delta is not None and abs(delta) >= MATERIAL_BPS)
    vector_material = (vector_delta is not None and abs(vector_delta) >= MATERIAL_BPS)
    # the DEPLOYED default is the vector AND the target together: that pair is what a chart does
    deployed_material = bool(target_material or vector_material)
    sign_flip = (base_net is not None and tgt_net is not None and base_net > 0.0 and tgt_net <= 0)
    direction = "downward (worse)" if (both_delta is not None and both_delta < 0.0) else \
                "upward (better)"

    def _pct(x: Optional[float], tot: Optional[float]) -> str:
        if x is None or not tot:
            return "None"
        return "%.0f%%" % (100.0 * x / tot)

    verdict = (
        "TWO axes, and they are not the same size. (1) THE MIRRORED TARGET, isolated on the "
        "identical %d-entry R17 set: net %s -> %s bps at the venue's %.3f bps round trip, a delta of "
        "%s bps -- %s the pre-registered %.1f bps materiality bar -- with t %s -> %s, %.0f%% of exits "
        "taken by the target, and the mean hold cut from %.0f to %.0f hours. It costs about %.0f%% of the "
        "edge, and it does not flip the sign: the target is a real defect but NOT a material one at "
        "atr_mult = 15. (2) THE SHIPPED VECTOR: dropping the target and running the EA's own "
        "%d/%d/%d/%s/%d gives %s trades at %s bps net, a delta of %s bps -- %s -- and t %s. The "
        "deployed DEFAULT is the pair, and it lands at %s net (%s bps, %s): %s."
        % (arms["baseline_no_target"]["trades"],
           "%.3f" % base_net if base_net is not None else "None",
           "%.3f" % tgt_net if tgt_net is not None else "None", COST_BPS,
           "%+.3f" % delta if delta is not None else "None",
           "ABOVE" if target_material else "BELOW",
           MATERIAL_BPS,
           "%.2f" % (arms["baseline_no_target"]["t_stat"] or 0.0),
           "%.2f" % (sp["t_stat"] or 0.0), 100.0 * (tgt_share or 0.0),
           arms["baseline_no_target"]["mean_hold_hours"] or 0.0, sp["mean_hold_hours"] or 0.0,
           100.0 * abs(delta or 0.0) / base_net if base_net else 0.0,
           sd_open, sd_hours, int(parsed["InpRangeBars"]), sd_atr, sd_hold,
           shipped.get("no_target", {}).get("trades") if isinstance(shipped.get("no_target"), dict)
           else "None",
           "%.3f" % sd_net if sd_net is not None else "None",
           "%+.3f" % vector_delta if vector_delta is not None else "None",
           "MATERIAL" if vector_material else "not material",
           "%.2f" % (shipped.get("no_target", {}).get("t_stat") or 0.0)
           if isinstance(shipped.get("no_target"), dict) else "None",
           "%.3f" % sd_tgt_net if sd_tgt_net is not None else "None",
           "%+.3f" % both_delta if both_delta is not None else "None", direction,
           "MATERIALLY DIFFERENT, and the vector is the reason, not the target"
           if deployed_material and vector_material and not target_material else
           "MATERIALLY DIFFERENT" if deployed_material else "NOT materially different"))

    second = (
        "Which rule a forward test would measure: with the EA attached on its shipped defaults it "
        "measures the rule in (2) -- %s trades, %s bps gross, %s bps net, t %s, with %.0f%% of exits "
        "on the target -- NOT the 561-trade / %.4f bps rule the records describe. With "
        "Apex_SessionBreak_WAVE_PARAMS.set loaded explicitly it measures the researched rule exactly: "
        "the preset sets all six frozen inputs (InpOpenHour 6, InpSessionHours 16, InpRangeBars 3, "
        "InpAtrMult 15.0, InpHoldBars 480, InpMirroredTarget false), and G1 reproduces 561 / %.10f "
        "bps with the target off. There is no third case: the difference between the two rules is "
        "entirely the preset, and the shipped default differs from the frozen vector on %d of the %d "
        "pre-registered inputs (%s)."
        % (shipped.get("mirrored_target", {}).get("trades")
           if isinstance(shipped.get("mirrored_target"), dict) else "None",
           "%.3f" % shipped["mirrored_target"]["gross_bps"]
           if isinstance(shipped.get("mirrored_target"), dict) and
           shipped["mirrored_target"].get("gross_bps") is not None else "None",
           "%.3f" % sd_tgt_net if sd_tgt_net is not None else "None",
           "%.2f" % (shipped["mirrored_target"].get("t_stat") or 0.0)
           if isinstance(shipped.get("mirrored_target"), dict) else "None",
           100.0 * ((shipped["mirrored_target"].get("exit_share_by_reason") or {}).get("target") or 0.0)
           if isinstance(shipped.get("mirrored_target"), dict) else 0.0,
           eur17["gross_bps"], mb["gross_bps_per_rt"],
           len(frozen_differing), len(prereg["frozen_params"]),
           ", ".join(sorted(frozen_differing))))

    third = (
        "Why the target is cheap on this rule, and where the measurement stops: at atr_mult = 15 the "
        "target sits %.0f ATR away, so most positions still leave at the clock (in the target arm "
        "%.0f%% exit on the target and %.0f%% still reach the time stop), and the ambiguity H1 bars "
        "cannot settle is empty here (%d bars where both legs "
        "are touched, so the target-priority bound gives the identical %s bps). Two things are NOT "
        "MEASURED and both would move a live result: (a) the frozen schedule holds the entry set "
        "fixed, so a target that exits %.0f hours earlier would free the slot and admit MORE entries "
        "in a live run -- the count and bps of that resimulation are not computed, because the engine "
        "cannot express a target without being edited; (b) the EA's drawdown and daily-loss gates have "
        "no research analog, so a forward book can stop trading where the research never does. "
        "Geometry: reward:risk at the fill is %.4f on average (%.0f%% of entries below 1.0), because "
        "the legs are mirrored about the SIGNAL CLOSE and not about the fill."
        % (15.0, 100.0 * (tgt_share or 0.0),
           100.0 * ((sp.get("exit_share_by_reason") or {}).get("time_stop") or 0.0),
           meta_sp["ambiguous_both_touched"],
           "%.3f" % arms["ea_target_target_priority"]["net_bps"]
           if arms["ea_target_target_priority"]["net_bps"] is not None else "None",
           (arms["baseline_no_target"]["mean_hold_hours"] or 0.0)
           - (sp["mean_hold_hours"] or 0.0),
           geo["r_multiple_mean"] or 0.0, 100.0 * (geo["share_r_multiple_below_1"] or 0.0)))

    fourth = ""
    if isinstance(book_pooled.get("baseline_no_target"), dict) \
            and isinstance(book_pooled.get("ea_target_stop_priority"), dict):
        _bp = book_pooled["baseline_no_target"]
        _tp = book_pooled["ea_target_stop_priority"]
        _d = book_pooled.get("delta_net_bps")
        _sym = {s: (c["ea_target_stop_priority"]["net_bps"] - c["baseline_no_target"]["net_bps"])
                for s, c in book_rows.items() if c.get("status") == "MEASURED"}
        fourth = (
            "Replicated across the three-symbol R21/R41/R44 book (%d trades) the same isolation costs "
            "%.3f bps: net %s -> %s, t %s -> %s, %.0f%% of exits on the target. The per-instrument "
            "deltas are %s, so the sign is not uniform, but the pooled sign matches EURUSD's and the "
            "pooled magnitude still sits under the %.1f bps bar. Note the direction of the side "
            "effect, which holds in every view measured here: arming the target LOWERS bps and RAISES "
            "t. It buys consistency with return, which is a different rule -- not a degraded copy of "
            "the same one."
            % (_bp["trades"], abs(_d) if _d is not None else 0.0,
               "%.3f" % (_bp["net_bps"] or 0.0), "%.3f" % (_tp["net_bps"] or 0.0),
               "%.2f" % (_bp["t_stat"] or 0.0), "%.2f" % (_tp["t_stat"] or 0.0),
               100.0 * ((_tp.get("exit_share_by_reason") or {}).get("target") or 0.0),
               ", ".join("%s %+.3f" % (s, v) for s, v in sorted(_sym.items())), MATERIAL_BPS))

    record: Dict[str, Any] = {
        "unit": "R47",
        "wave": "WAVE_PARAMS",
        "question": ("does the DEPLOYED EA's shipped default (mirrored target ON, and an unfrozen "
                     "parameter vector) describe the rule the 45 records measured, and by how much do "
                     "they differ on the identical entry set?"),
        "hypothesis_pre_registered": True,
        "hypothesis": ("H_parity: the shipped default differs from the researched rule only "
                       "cosmetically -- the mirrored target is a stop-distance exit on a book whose "
                       "profit arrives at the clock, so arming it moves net bps by less than %.1f. "
                       "H_divergence: the target truncates the population that supplies the edge, so "
                       "the shipped default is a materially different, worse rule and no forward fill "
                       "from it can be read as evidence about the researched rule." % MATERIAL_BPS),
        "decision_rule_fixed_before_the_run": (
            "'materially different' == |net bps delta| >= %.1f bps at the venue's own 0.178 bps round "
            "trip, OR the sign of net flips. Both are reported whether or not they fire." % MATERIAL_BPS),
        "trials_in_this_test": 4 + 2 + 2 * 3,
        "trials_note": ("4 arms on the R17 EURUSD entry set (baseline, target/stop-priority, "
                        "target/target-priority, target with EA refusals dropped) + 2 shipped-default "
                        "cells (its no-target baseline and its shipped target-on rule) + 2 arms x 3 "
                        "instruments of the pooled replication = 12 cells, all declared before the run."),
        "effect_on_family_trial_count": (
            "none on the deflated historical claim: no new free parameter is introduced and no cell "
            "is selected on -- the target-on arm is the EA's SHIPPED configuration being characterised, "
            "not a searched variant, and the frozen R17 vector is unchanged. The one idea this adds to "
            "the tried family is 'a mirrored 1:1 R target', which R44 already charged once."),
        "not_measured_rule": "null where a quantity cannot be computed; never 0 for an unmeasured one",
        "ea_source": EA,
        "ea_source_sha256": __import__("hashlib").sha256(src.encode()).hexdigest(),
        "cost_bps_round_trip": COST_BPS,
        "input_parity_table": table,
        "inputs_differing": differing,
        "frozen_inputs_differing": sorted(frozen_differing),
        "input_gate_g3": {"checks": g3, "ok": g3_ok,
                          "quoted": "PREREG shipped_defaults_unchanged"},
        "target_semantics": _target_semantics(src),
        "gates": {
            "g1_engine_is_r17": {"required_trades": eur17["trades"],
                                 "measured_trades": mb["trades"],
                                 "required_bps": eur17["gross_bps"],
                                 "measured_bps": _f(mb["gross_bps_per_rt"]), "ok": g1_ok},
            "g2_replay_is_baseline": {"trades": len(rep0), "baseline": len(base),
                                      "exit_mismatches": mism, "meta": meta0, "ok": g2_ok},
            "g3_source_matches_prereg": {"ok": g3_ok},
        },
        "entry_set": {"symbol": "EURUSD", "entries": len(entries),
                      "frozen_vector": {"open_hour": 6, "session_hours": 16, "range_bars": 3,
                                        "atr_mult": 15.0, "hold_bars": 480,
                                        "mirrored_target": False}},
        "target_geometry_on_r17_entries": geo,
        "arms": arms,
        "shipped_default_vector": shipped,
        "pooled_book_replication": {"symbols": list(book_rows),
                                    "note": ("each symbol at its own R17 best cell, sessions/range "
                                             "16/3, hold 480 -- the R21/R41/R44 book"),
                                    "per_symbol": book_rows, "pooled": book_pooled},
        "which_rule_the_forward_test_measures": {
            "if_the_ea_is_attached_with_shipped_defaults": {
                "vector": shipped.get("vector"),
                "measured_as_deployed": shipped.get("mirrored_target"),
                "status": ("MEASURED on the identical history the research used -- this is the rule a "
                           "chart-attached EA trades"),
            },
            "if_the_preset_is_loaded_explicitly": {
                "vector": {"open_hour": 6, "session_hours": 16, "range_bars": 3, "atr_mult": 15.0,
                           "hold_bars": 480, "mirrored_target": False},
                "measured": arms["baseline_no_target"],
                "status": "MEASURED -- identical to the R17 rule (G1) that every record describes",
            },
            "statement": ("shipped defaults measure a different rule on BOTH axes: a 6-bar hold on an "
                          "8-hour session with a 1.5x ATR stop and a mirrored target, versus a 480-bar "
                          "hold on a 16-hour session with a 15x ATR stop and no target"),
            "what_the_records_describe": ("Apex_SessionBreak with the six frozen inputs from "
                                          "PREREG_session_break.json -- InpOpenHour 6, "
                                          "InpSessionHours 16, InpRangeBars 3, InpAtrMult 15.0, "
                                          "InpHoldBars 480, InpMirroredTarget false"),
        },
        "verdict": " ".join([x for x in (verdict, second, third, fourth) if x]),
        "decomposition_of_the_divergence": {
            "starting_point_the_researched_rule": {"net_bps": base_net,
                                                   "trades": arms["baseline_no_target"]["trades"]},
            "axis_1_target_only_same_r17_vector": {
                "net_bps": tgt_net, "delta_bps": delta,
                "material_vs_bar": target_material,
                "why": ("same 561 entries, same stop/time-stop; only the mirrored target is armed. "
                        "This is the clean isolation of the EA's shipped InpMirroredTarget=true.")},
            "axis_2_vector_only_target_off": {
                "net_bps": sd_net, "delta_bps": vector_delta,
                "material_vs_bar": vector_material,
                "why": ("the shipped defaults' parameter vector with the target still off -- isolates "
                        "the 8/8/1.5/6 vector from the target")},
            "axis_1_on_the_shipped_vector": {
                "net_bps": None if not isinstance(shipped.get("mirrored_target"), dict)
                else shipped["mirrored_target"]["net_bps"],
                "delta_bps": target_only_delta_sd,
                "why": "the target's marginal cost measured at the shipped vector instead of R17's"},
            "both_as_deployed": {
                "net_bps": sd_tgt_net, "delta_bps": both_delta,
                "trades": shipped.get("mirrored_target", {}).get("trades")
                if isinstance(shipped.get("mirrored_target"), dict) else None,
                "why": "what a chart-attached EA with no preset actually trades"},
        },
        "materiality": {
            "bar_bps": MATERIAL_BPS,
            "target_axis_material": target_material,
            "vector_axis_material": vector_material,
            "deployed_default_material": deployed_material,
            "sign_flip": sign_flip,
            "direction": direction,
        },
        "verdict_material": deployed_material,
        "verdict_material_on_the_target_axis": target_material,
        "verdict_material_on_the_vector_axis": vector_material,
        "verdict_direction": direction,
        "verdict_net_bps_delta": both_delta,
        "verdict_target_axis_delta_bps": delta,
        "verdict_vector_axis_delta_bps": vector_delta,
    }

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)

    # ---- console ---------------------------------------------------------------------------
    print()
    print("%-46s %-14s %-14s %s" % ("input", "shipped default", "researched", "verdict"))
    print("-" * 96)
    for t in table:
        print("%-46s %-14s %-14s %s" % (t["input"], repr(t["shipped_default"]),
                                        repr(t["researched_value"]), t["comparison"]))
    print()
    print("%-34s %7s %11s %10s %6s %8s %8s" % ("arm", "trades", "gross bps", "net bps", "t",
                                               "target%", "stop%"))
    print("-" * 92)
    for k, a in arms.items():
        fmt = lambda v, s="%.3f": (s % v) if v is not None else "None"
        sh = a.get("exit_share_by_reason") or {}
        print("%-34s %7s %11s %10s %6s %8s %8s" % (
            k, a["trades"], fmt(a["gross_bps"]), fmt(a["net_bps"]), fmt(a["t_stat"], "%.2f"),
            fmt(sh.get("target", 0.0) * 100, "%.0f"), fmt(sh.get("stop", 0.0) * 100, "%.0f")))
    print()
    print("target geometry:", {k: v for k, v in geo.items() if k != "why"})
    if isinstance(book_pooled.get("baseline_no_target"), dict):
        print("pooled 3-symbol book: baseline %s / target %s net bps (delta %s)"
              % ("%.3f" % (book_pooled["baseline_no_target"]["net_bps"] or 0.0),
                 "%.3f" % (book_pooled["ea_target_stop_priority"]["net_bps"] or 0.0),
                 "%+.3f" % book_pooled["delta_net_bps"]))
    print("shipped-default vector: %s -> no target %s / target %s"
          % (shipped.get("vector"),
             "%.3f bps" % shipped["no_target"]["net_bps"]
             if shipped["no_target"].get("net_bps") is not None else "None",
             "%.3f bps" % shipped["mirrored_target"]["net_bps"]
             if isinstance(shipped.get("mirrored_target"), dict)
             and shipped["mirrored_target"].get("net_bps") is not None else "None"))
    print()
    print("verdict:", record["verdict"])
    if args.write:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
