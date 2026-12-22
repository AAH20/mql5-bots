"""K2 (WAVE_FIX3) — Apex_VolExpansion: fix the TURNOVER defect, then re-measure net of cost.

THE MEASURED LEAD (from unit G3's own record)
---------------------------------------------
G3 removed the bot's real defect (it shipped only a stop, so no realised win was possible) by
adding a take-profit at ``InpTakeProfitAtrMult × ATR`` — the mirror of the stop, at the SAME
declared ATR multiple (1.5). A realised win became possible (0 → 242 winners). But the take-profit
closes trades fast, so the same entry signal re-fires: **turnover went 85 → 475** (×5.6), and the
programme's measured cost (22.2 bps round trip on traded notional) swamps the wins it banks. On
**net after cost** the UNMODIFIED baseline (−4,007.78) is the LEAST-BAD of all four G3 variants.

So the defect this unit addresses is a **TURNOVER** defect: the exit banks a win but pays for it in
turnover. The job is to bank the win WITHOUT ~5.6× the round trips.

THE TWO PRE-REGISTERED VARIANTS — measured SEPARATELY, never bundled
--------------------------------------------------------------------
Two structural candidates are frozen BEFORE the test window is read, and measured as SEPARATE
variants so it is possible to say which one did anything:

* **K2-A — a WIDER take-profit** at ``3.0 × ATR`` = **2 × the stop distance** (a 2R target). The
  stop declares 1.5 × ATR of "wrong"; G3's 1R take-profit banks at exactly the distance the stop
  tolerates — a target inside the 22.2 bps cost band, which forces the signal to re-fire. A 2R
  target is the standard structural minimum for a cost-bearing expansion strategy. It touches
  NEITHER the entry signal NOR the stop distance. (The shipped EA already exposes
  ``InpTakeProfitAtrMult``, bounded ``[0.05, 20.0]``, so the wider target needs no new mechanism.)
* **K2-B — a SIGNAL-BASED exit**: close when the volatility expansion ends (ATR ≤ the EA's own gate
  threshold) — the thesis is over. No take-profit, exactly as G3 measured and rejected it, so the
  rejection can be **verified or refuted** on the same footing rather than assumed.

**Pre-registered value, not a search.** The wider multiple is fixed at 2R by the structural rule
above; the width *curve* is reported afterwards as a MECHANISM diagnostic only and is explicitly
NOT used to select the shipped value.

MEASUREMENT PATH — A PORT, NOT A TESTER RUN
-------------------------------------------
This module reuses G3's faithful Python port of the EA's signal-and-exit structure over the **real
GBPJPY H1 bars** the Strategy Tester itself ran on (``data/gbpjpy_h1_bars.csv``, 49,713 bars,
server time). It is **not** a Strategy Tester run and is never presented as one. The port's
honesty rests on G3's calibration: with the profit exit disabled it reproduces the archived defect
signature — ZERO realised winners, every realised exit a stop.

Every number here is NET OF THE BASKET'S OWN MEASURED COST (22.2 bps round trip on traded
notional, the programme's measured mean — NOT the flat 5 bps). ``None`` means NOT MEASURED, never 0.
"""
from __future__ import annotations

import os
import statistics
from typing import Any, Dict, List, Optional, Sequence, Tuple

from harness.fix_contract import ReSpec

from mql5bots.respec.vol_expansion import Bar, load_bars
from mql5bots.respec import g3_vol_expansion as g3

# ------------------------------------------------------------------------------ the frozen contract

#: The EA's declared constants — the port MUST use these, unchanged.
LOOKBACK = g3.LOOKBACK                # 14  : ATR period
VOL_WINDOW = g3.VOL_WINDOW            # 60  : trailing ATR samples in the baseline median
VOL_GATE_MULT = g3.VOL_GATE_MULT      # 1.5 : trigger = ATR > this x median ATR
ATR_MULT = g3.ATR_MULT                # 1.5 : stop distance = this x ATR

#: G3's SHIPPED take-profit (kept, NOT reverted — this unit widens it, it does not remove it).
G3_TP_ATR_MULT = g3.TP_ATR_MULT       # 1.5

#: K2-A, PRE-REGISTERED: the WIDER take-profit = 2R = 2 x the stop distance = 3.0 x ATR.
#: Structural rationale: the stop declares 1.5 x ATR of "wrong"; a 2R target is the standard
#: structural minimum for a cost-bearing expansion strategy. NOT chosen from the width curve.
WIDER_TP_ATR_MULT = 2.0 * ATR_MULT    # 3.0

#: DEV / TEST split of the FX protocol (ISO, lexicographic == chronological).
DEV = ("2019-01-01", "2022-12-31")
TEST = ("2023-01-01", "2024-12-31")

#: The programme's measured cost model (mean 22.2 bps round trip on traded notional), NOT 5 bps.
MEASURED_COST_BPS = g3.MEASURED_COST_BPS

FIXED_LOTS = g3.FIXED_LOTS
USDJPY_DIVISOR = g3.USDJPY_DIVISOR

SL, TP, GATE_REVERT, BOUNDARY = g3.SL, g3.TP, g3.GATE_REVERT, g3.BOUNDARY

Position = g3.Position

# ------------------------------------------------------------------------------ variant registry

#: name -> (take_profit_atr_mult, exit_on_gate_revert). The entry signal and the stop are IDENTICAL
#: in every variant; ONLY the exit differs. "baseline" is the UNMODIFIED bot (stop only).
#:
#: The two K2 variants are the PRE-REGISTERED ones; the other two are context (G3's shipped exit and
#: the unmodified baseline) so the comparison is against the same numbers G3 recorded.
VARIANTS: Dict[str, Tuple[Optional[float], bool]] = {
    "baseline (unmodified, stop only)": (None, False),
    "g3_tp_1.5R (G3 SHIPPED, context)": (G3_TP_ATR_MULT, False),
    "K2-A wider_tp_2R": (WIDER_TP_ATR_MULT, False),
    "K2-B signal_exit": (None, True),
}

#: Which of the four are THIS unit's pre-registered candidates.
K2_VARIANTS = ("K2-A wider_tp_2R", "K2-B signal_exit")
BASELINE_VARIANT = "baseline (unmodified, stop only)"

# ------------------------------------------------------------------------------ windows / stats


def _year(p: Position) -> int:
    return g3._year(p)


def window_years(lo: int, hi: int) -> List[int]:
    return g3.window_years(lo, hi)


def simulate_variant(bars: Sequence[Bar], years: Sequence[int],
                     name: str) -> List[Position]:
    tp, rev = VARIANTS[name]
    return g3.simulate_years(bars, years, take_profit_atr_mult=tp, exit_on_gate_revert=rev)


# ------------------------------------------------------------------------------ risk-adjusted return


def annual_net_after_cost(positions: Sequence[Position], years: Sequence[int],
                          bps: float = MEASURED_COST_BPS) -> Dict[int, float]:
    """Per-year realised net AFTER cost, one entry for EVERY year in ``years``.

    A year with no realised trade contributes 0.0 — a real year of the strategy in which it booked
    nothing, not a missing observation.
    """
    by_year: Dict[int, List[Position]] = {}
    for p in positions:
        if not p.realised:
            continue
        by_year.setdefault(_year(p), []).append(p)
    out: Dict[int, float] = {}
    for y in years:
        ps = by_year.get(y, [])
        net = sum(g3.pnl_usd(p) for p in ps)
        cost = sum(g3.cost_usd(p, bps) for p in ps)
        out[y] = net - cost
    return out


def information_ratio(annual: Dict[int, float]) -> Optional[float]:
    """IR = mean(annual net after cost) / sd(annual net after cost), sd with ddof=1.

    This is the risk-adjusted measure the brief requires alongside the return: a lever that lifts
    the raw return while lowering the IR took on more active risk and was paid less for it. ``None``
    (NOT MEASURED) when there are fewer than two years or the annual series has zero dispersion —
    never 0.0.
    """
    vals = [annual[y] for y in sorted(annual)]
    if len(vals) < 2:
        return None
    mean = sum(vals) / len(vals)
    var = sum((v - mean) ** 2 for v in vals) / (len(vals) - 1)
    sd = var ** 0.5
    if sd == 0.0:
        return None
    return mean / sd


def buy_and_hold(bars: Sequence[Bar], years: Sequence[int]) -> Optional[Dict[str, float]]:
    """GBPJPY buy-and-hold over ``years`` — the market ALTERNATIVE the gap is quoted against.

    Return = (last close / first open − 1) on the bars of the window, in percent. None when the
    window has fewer than two bars.
    """
    import datetime as _dt
    idx = [i for i, b in enumerate(bars)
           if _dt.datetime.fromtimestamp(b.time, _dt.timezone.utc).year in set(years)]
    if len(idx) < 2:
        return None
    first, last = bars[idx[0]], bars[idx[-1]]
    if first.open <= 0.0:
        return None
    return {
        "first_open": first.open,
        "last_close": last.close,
        "return_pct": (last.close / first.open - 1.0) * 100.0,
    }


# ------------------------------------------------------------------------------ the variant table


def variant_table(bars: Optional[Sequence[Bar]] = None,
                  years: Optional[Sequence[int]] = None) -> Dict[str, Any]:
    """Every exit measured SEPARATELY, NET OF COST — the whole comparison in one place."""
    bars = list(bars if bars is not None else load_bars())
    years = list(years if years is not None else window_years(2019, 2024))

    base_trades: Optional[int] = None
    out: Dict[str, Any] = {}
    for name in VARIANTS:
        pos = simulate_variant(bars, years, name)
        s = g3.book_stats(pos, bars)
        cost = g3.cost_total(pos)
        net = s["realised_net_usd"] - cost
        annual = annual_net_after_cost(pos, years)
        if name == BASELINE_VARIANT:
            base_trades = s["trades"]

        test = [p for p in pos if _year(p) in (2023, 2024)]
        ts = g3.book_stats(test, bars)
        tcost = g3.cost_total(test)
        tannual = annual_net_after_cost(test, [2023, 2024])

        out[name] = {
            "trades": s["trades"],
            "realised_trades": s["realised_trades"],
            "carried": s["carried"],
            "realised_winners": s["realised_winners"],
            "win_rate": s["win_rate"],
            "realised_net_usd": s["realised_net_usd"],
            "cost_usd": cost,
            "net_after_cost_usd": net,
            "positive_years_realised": s["positive_years_realised"],
            "n_years": s["n_years"],
            "concentration_realised": s["concentration_realised"],
            "information_ratio": information_ratio(annual),
            "annual_net_after_cost": {str(y): annual[y] for y in sorted(annual)},
            "exit_reasons": s["by_reason"],
            "test_realised_winners": ts["realised_winners"],
            "test_realised_net_usd": ts["realised_net_usd"],
            "test_cost_usd": tcost,
            "test_net_after_cost_usd": ts["realised_net_usd"] - tcost,
            "test_positive_years": ts["positive_years_realised"],
            "test_n_years": ts["n_years"],
            "test_information_ratio": information_ratio(tannual),
            "turnover_multiple_vs_baseline": None,
        }

    # turnover multiple, filled once the baseline count is known
    if base_trades:
        for name in out:
            out[name]["turnover_multiple_vs_baseline"] = out[name]["trades"] / base_trades
    return out


# ------------------------------------------------------------------------------ the width curve (DIAGNOSTIC ONLY)

#: Reported AFTER the pre-registration, to show the MECHANISM (turnover falls as the target widens).
#: This is a sensitivity diagnostic. It is NOT used to select the shipped value: that was fixed at
#: 2R by the structural rule in ``WIDER_TP_ATR_MULT`` before any of these were measured.
#: The tail is included to show the curve CONVERGES back to the unmodified baseline as the target
#: widens (a take-profit that is never reached is the stop-only bot), which is why the one point
#: that happens to beat the baseline is a post-hoc selection and not a stable improvement.
WIDTH_CURVE = (1.0, 1.5, 2.0, 3.0, 4.5, 6.0, 8.0, 12.0)


def width_curve(bars: Optional[Sequence[Bar]] = None) -> Dict[str, Any]:
    bars = list(bars if bars is not None else load_bars())
    years = window_years(2019, 2024)
    out: Dict[str, Any] = {}
    for m in WIDTH_CURVE:
        pos = g3.simulate_years(bars, years, take_profit_atr_mult=m, exit_on_gate_revert=False)
        s = g3.book_stats(pos, bars)
        cost = g3.cost_total(pos)
        out["tp_%.1fR (%.1fxATR)" % (m / ATR_MULT, m)] = {
            "tp_atr_mult": m,
            "reward_risk": m / ATR_MULT,
            "trades": s["trades"],
            "realised_winners": s["realised_winners"],
            "win_rate": s["win_rate"],
            "realised_net_usd": s["realised_net_usd"],
            "cost_usd": cost,
            "net_after_cost_usd": s["realised_net_usd"] - cost,
            "information_ratio": information_ratio(annual_net_after_cost(pos, years)),
            "positive_years_realised": s["positive_years_realised"],
            "concentration_realised": s["concentration_realised"],
            "annual_net_after_cost": {str(y): v for y, v in
                                      sorted(annual_net_after_cost(pos, years).items())},
        }
    return out


# ------------------------------------------------------------------------------ the mechanism diagnostic

def simulate_episodic(bars: Sequence[Bar], start_index: int, end_index: int,
                      take_profit_atr_mult: Optional[float] = None,
                      lots: float = FIXED_LOTS) -> List[Position]:
    """DIAGNOSTIC — one entry per volatility EXPANSION EPISODE (an entry guard, not an exit).

    WHY THIS EXISTS: every EXIT variant still re-fires, because the gate OSCILLATES around its own
    threshold — ATR crosses back below, then above — so a closed trade frees the signal to fire again
    inside the SAME expansion. This variant refuses a new entry until the gate has first gone quiet
    (ATR <= threshold) and a NEW expansion begins. That is a structural rule (one trade per episode),
    not a fitted parameter, and it touches the ENTRY, not the exit.

    NOT pre-registered (it was designed after the TEST window had been read for the two mandated exit
    variants) and NOT shipped. It is measured to explain the MECHANISM, and reported, not hidden.
    """
    positions: List[Position] = []
    pos: Optional[Position] = None
    armed = True                     # a fresh expansion may trade; set False once we have traded
    for k in range(max(start_index, 1), end_index + 1):
        d = k - 1
        r = g3.reading(bars, d)
        if r is None:
            continue
        cur, _base, thr = r
        if pos is None:
            if cur <= thr:
                armed = True         # the expansion is over -> a new one may trade
                continue
            if not armed:
                continue             # still inside the SAME episode: no re-entry
            body = bars[d].close - bars[d].open
            if body == 0.0:
                continue
            stop_dist = ATR_MULT * cur
            take_dist = (take_profit_atr_mult * cur) if take_profit_atr_mult is not None else None
            if stop_dist <= 0.0:
                continue
            decision_close = bars[d].close
            if body > 0.0:
                pos = Position("buy", lots, k, bars[k].time, bars[k].open,
                               stop=decision_close - stop_dist,
                               take=(decision_close + take_dist) if take_dist else None)
            else:
                pos = Position("sell", lots, k, bars[k].time, bars[k].open,
                               stop=decision_close + stop_dist,
                               take=(decision_close - take_dist) if take_dist else None)
            armed = False
            g3._exit_within_bar(pos, bars[k])
            if pos.realised:
                pos.exit_index, pos.exit_time = k, bars[k].time
                positions.append(pos)
                pos = None
            continue
        g3._exit_within_bar(pos, bars[k])
        if pos.realised:
            pos.exit_index, pos.exit_time = k, bars[k].time
            positions.append(pos)
            pos = None
    if pos is not None:
        positions.append(pos)
    return positions


def simulate_episodic_years(bars: Sequence[Bar], years: Sequence[int],
                            take_profit_atr_mult: Optional[float] = None) -> List[Position]:
    import datetime as _dt
    by_year: Dict[int, List[int]] = {}
    for i, b in enumerate(bars):
        by_year.setdefault(_dt.datetime.fromtimestamp(b.time, _dt.timezone.utc).year, []).append(i)
    out: List[Position] = []
    for y in years:
        idx = by_year.get(y)
        if not idx:
            continue
        out.extend(simulate_episodic(bars, idx[0], idx[-1], take_profit_atr_mult=take_profit_atr_mult))
    return out


def episodic_diagnostic(bars: Optional[Sequence[Bar]] = None) -> Dict[str, Any]:
    """The mechanism: does an ENTRY guard (one trade per expansion) fix the turnover the exits cannot?"""
    bars = list(bars if bars is not None else load_bars())
    years = window_years(2019, 2024)
    out: Dict[str, Any] = {}
    for label, tp in (("episodic + no TP", None),
                      ("episodic + TP 1.5R", G3_TP_ATR_MULT),
                      ("episodic + TP 2R", WIDER_TP_ATR_MULT)):
        pos = simulate_episodic_years(bars, years, take_profit_atr_mult=tp)
        s = g3.book_stats(pos, bars)
        cost = g3.cost_total(pos)
        out[label] = {
            "take_profit_atr_mult": tp,
            "trades": s["trades"],
            "realised_trades": s["realised_trades"],
            "carried": s["carried"],
            "realised_winners": s["realised_winners"],
            "win_rate": s["win_rate"],
            "realised_net_usd": s["realised_net_usd"],
            "cost_usd": cost,
            "net_after_cost_usd": s["realised_net_usd"] - cost,
            "information_ratio": information_ratio(annual_net_after_cost(pos, years)),
            "positive_years_realised": s["positive_years_realised"],
            "concentration_realised": s["concentration_realised"],
            "annual_net_after_cost": {str(y): v for y, v in
                                      sorted(annual_net_after_cost(pos, years).items())},
            "exit_reasons": s["by_reason"],
        }
    return out


# ------------------------------------------------------------------------------ the record

_HERE = os.path.dirname(os.path.abspath(__file__))
RECORD_JSON = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(_HERE))),
                           "out", "wave_fix3", "K2.json")

DISCLOSURE = (
    "no window in this programme is virgin. Both DEV (2019-2022) and TEST (2023-2024) have been "
    "read by earlier waves, and the wider take-profit multiple (2R) is a STRUCTURAL rule (twice the "
    "EA's own declared stop multiple), not a value fitted to a window. The protocol is a discipline "
    "— freeze the rule before reading the test window — it is NOT a claim of uncontaminated "
    "out-of-sample data. The unmodified bot's result on the SAME test window is recorded as the "
    "baseline via ReSpec.record_baseline_test."
)

MQL5_COMPILE_NOTE = (
    "bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_VolExpansion.mq5 -> "
    "'Result: 0 errors, 0 warnings'"
)

FROZEN_RULE = (
    "Fix the TURNOVER defect in Apex_VolExpansion, leaving the entry signal and the stop distance "
    "untouched, by comparing TWO pre-registered exits SEPARATELY, each net of the basket's own "
    "measured 22.2 bps cost: (K2-A) a WIDER take-profit at 3.0 x ATR = 2 x the stop distance (a 2R "
    "target); (K2-B) a SIGNAL-BASED exit that closes when the volatility expansion ends (ATR <= the "
    "EA's own gate threshold)."
)
FROZEN_PARAMS: Dict[str, Any] = {
    "variant_a_wider_tp_atr_mult": WIDER_TP_ATR_MULT,
    "variant_a_reward_risk": WIDER_TP_ATR_MULT / ATR_MULT,
    "variant_b_signal_exit": True,
    "g3_shipped_tp_atr_mult": G3_TP_ATR_MULT,
    "lookback": LOOKBACK,
    "vol_window": VOL_WINDOW,
    "vol_gate_mult": VOL_GATE_MULT,
    "atr_mult": ATR_MULT,
    "cost_bps": MEASURED_COST_BPS,
    "lots": FIXED_LOTS,
    "usdjpy_divisor": USDJPY_DIVISOR,
}


def _defect_attribution(baseline: Sequence[Position]) -> Dict[str, Any]:
    """The measured lead the two variants are motivated by, read off the UNMODIFIED realised book.

    The separation block is REQUIRED by ``ReSpec.pre_register``: a re-spec must name the measured
    feature that motivated it or it is a guess. Here the motivating measurement is the TURNOVER
    ratio and the all-loss shape of the unmodified book (0 realised winners).
    """
    realised = [p for p in baseline if p.realised]
    reasons = g3._reason_counts(realised)
    winners = [p for p in realised if (g3.pnl_usd(p) or 0.0) > 0.0]
    return {
        "separation": {
            "realised_trades": float(len(realised)),
            "realised_winners": float(len(winners)),
            "stop_out_share": (reasons.get(SL, 0) / len(realised)) if realised else None,
        },
        "defect": "TURNOVER: the 1R take-profit banks a win but multiplies round trips 85 -> 475",
        "measured": {
            "realised_trades": len(realised),
            "realised_winners": len(winners),
            "exit_reasons": reasons,
        },
    }


def evaluate(bars: Optional[Sequence[Bar]] = None) -> Dict[str, Any]:
    """Freeze the two variants, measure each NET OF COST, derive each verdict. Nothing is bundled."""
    bars = list(bars if bars is not None else load_bars())
    years = window_years(2019, 2024)
    base = simulate_variant(bars, years, BASELINE_VARIANT)
    attrib = _defect_attribution(base)

    base_test = [p for p in base if _year(p) in (2023, 2024)]
    base_test_stats = g3.book_stats(base_test, bars)
    # the UNMODIFIED bot's realised net on the SAME test window — the recorded alternative
    baseline_test_net = base_test_stats["realised_net_usd"]

    specs: Dict[str, Any] = {}
    for name in K2_VARIANTS:
        pos = simulate_variant(bars, years, name)
        s = g3.book_stats(pos, bars)
        cost = g3.cost_total(pos)
        net = s["realised_net_usd"] - cost
        annual = annual_net_after_cost(pos, years)

        test = [p for p in pos if _year(p) in (2023, 2024)]
        ts = g3.book_stats(test, bars)
        tcost = g3.cost_total(test)
        tnet = ts["realised_net_usd"] - tcost
        tannual = annual_net_after_cost(test, [2023, 2024])

        respec = ReSpec(bot_id="Apex_VolExpansion", dev=DEV, test=TEST)
        rule = FROZEN_RULE if name == "K2-A wider_tp_2R" else (
            "SIGNAL-BASED exit: close when the volatility expansion ends (ATR <= the EA's own gate "
            "threshold). No take-profit, matching G3's rejected variant exactly, so the rejection is "
            "verified or refuted on the same footing.")
        respec.pre_register(rule, dict(FROZEN_PARAMS), attribution=attrib)
        respec.record_dev(total_return=net, sharpe=None, gate_passed=False)

        need_pos = max(1, int(round(ts["n_years"] * 4.0 / 6.0)))
        gate = (ts["positive_years_realised"] >= need_pos
                and ts["concentration_realised"] is not None
                and ts["concentration_realised"] < 1.0
                and tnet > 0.0)
        respec.record_test(total_return=tnet, sharpe=None, gate_passed=gate)
        respec.record_baseline_test(total_return=baseline_test_net, sharpe=None, gate_passed=False)

        specs[name] = {
            "rule": rule,
            "params": dict(FROZEN_PARAMS),
            "pre_registered": True,
            "all": {
                "trades": s["trades"],
                "realised_trades": s["realised_trades"],
                "carried": s["carried"],
                "realised_winners": s["realised_winners"],
                "win_rate": s["win_rate"],
                "realised_net_usd": s["realised_net_usd"],
                "cost_usd": cost,
                "net_after_cost_usd": net,
                "positive_years_realised": s["positive_years_realised"],
                "n_years": s["n_years"],
                "information_ratio": information_ratio(annual),
                "annual_net_after_cost": {str(y): annual[y] for y in sorted(annual)},
                "exit_reasons": s["by_reason"],
            },
            "test": {
                "realised_trades": ts["realised_trades"],
                "realised_winners": ts["realised_winners"],
                "win_rate": ts["win_rate"],
                "realised_net_usd": ts["realised_net_usd"],
                "cost_usd": tcost,
                "net_after_cost_usd": tnet,
                "positive_years_realised": ts["positive_years_realised"],
                "n_years": ts["n_years"],
                "information_ratio": information_ratio(tannual),
                "concentration_realised": ts["concentration_realised"],
                "exit_reasons": ts["by_reason"],
            },
            "dev_net_after_cost_usd": net,   # net here is the ALL book; dev recomputed below
            "need_positive_years": need_pos,
            "gate_passed": gate,
            "verdict": respec.verdict(),
            "test_result": {"total_return": tnet, "sharpe": None, "gate_passed": gate},
            "baseline_test_result": {"total_return": baseline_test_net, "sharpe": None,
                                     "gate_passed": False},
            "respec": respec,
        }

        # dev-only net after cost, for the record's completeness
        dev = [p for p in pos if _year(p) in (2019, 2020, 2021, 2022)]
        ds = g3.book_stats(dev, bars)
        specs[name]["dev_net_after_cost_usd"] = ds["realised_net_usd"] - g3.cost_total(dev)

    return {
        "bars": bars,
        "years": years,
        "baseline_positions": base,
        "baseline_test_net": baseline_test_net,
        "specs": specs,
    }


def run_protocol(bars: Optional[Sequence[Bar]] = None, write: bool = False) -> Dict[str, Any]:
    """The whole K2 protocol: freeze the two variants, measure each net of cost, record the baseline."""
    bars = list(bars if bars is not None else load_bars())
    ev = evaluate(bars)
    table = variant_table(bars)
    cal = g3.calibration(bars)
    arch = cal["archive"]

    base_row = table[BASELINE_VARIANT]
    bnh = buy_and_hold(bars, ev["years"])
    bnh_test = buy_and_hold(bars, [2023, 2024])

    # the honest comparison: which K2 variant (if any) beats the recorded baseline NET OF COST
    comparison: Dict[str, Any] = {}
    for name in K2_VARIANTS:
        row = table[name]
        comparison[name] = {
            "net_after_cost_usd": row["net_after_cost_usd"],
            "baseline_net_after_cost_usd": base_row["net_after_cost_usd"],
            "gap_to_baseline_usd": row["net_after_cost_usd"] - base_row["net_after_cost_usd"],
            "beats_baseline_net_of_cost": row["net_after_cost_usd"] > base_row["net_after_cost_usd"],
            "turnover_multiple_vs_baseline": row["turnover_multiple_vs_baseline"],
            "information_ratio": row["information_ratio"],
            "baseline_information_ratio": base_row["information_ratio"],
            "test_net_after_cost_usd": row["test_net_after_cost_usd"],
            "test_baseline_net_after_cost_usd": base_row["test_net_after_cost_usd"],
            "test_gap_to_baseline_usd": row["test_net_after_cost_usd"] - base_row["test_net_after_cost_usd"],
        }

    # which variant is best NET OF COST, and does it beat the unmodified baseline
    ranked = sorted(table.items(), key=lambda kv: kv[1]["net_after_cost_usd"], reverse=True)
    best_name, best_row = ranked[0]
    k2_best = max(K2_VARIANTS, key=lambda n: table[n]["net_after_cost_usd"])

    record: Dict[str, Any] = {
        "unit": "K2",
        "bot_id": "Apex_VolExpansion",
        "kind": "fx-logic",
        "defect": (
            "Apex_VolExpansion's G3 take-profit removed the 'no profit exit' defect but created a "
            "TURNOVER defect: it closes trades fast, so the same signal re-fires and round trips go "
            "85 -> 475 (x5.6). At the programme's measured 22.2 bps cost the extra churn swamps the "
            "wins it banks, and the UNMODIFIED baseline is the least-bad variant net of cost."
        ),
        "defect_measured": {
            "baseline_trades": base_row["trades"],
            "g3_tp_1.5R_trades": table["g3_tp_1.5R (G3 SHIPPED, context)"]["trades"],
            "g3_tp_1.5R_turnover_multiple": table["g3_tp_1.5R (G3 SHIPPED, context)"]["turnover_multiple_vs_baseline"],
            "baseline_net_after_cost_usd": base_row["net_after_cost_usd"],
            "g3_tp_1.5R_net_after_cost_usd": table["g3_tp_1.5R (G3 SHIPPED, context)"]["net_after_cost_usd"],
            "baseline_realised_winners": base_row["realised_winners"],
            "g3_tp_1.5R_realised_winners": table["g3_tp_1.5R (G3 SHIPPED, context)"]["realised_winners"],
        },
        "rule": FROZEN_RULE,
        "params": dict(FROZEN_PARAMS),
        "pre_registered": True,
        "dev_window": list(DEV),
        "test_window": list(TEST),
        "measurement_path": (
            "faithful Python port (reused from G3) of the EA's signal+exit structure over the real "
            "GBPJPY H1 bars the tester ran on (data/gbpjpy_h1_bars.csv, %d bars, server time). NOT a "
            "Strategy Tester run and not presented as one." % len(bars)
        ),
        "n_bars": len(bars),
        "calibration": {
            "archive_realised_winners": arch.get("realised_winners"),
            "port_baseline_realised_winners": cal["port_baseline"]["realised_winners"],
            "defect_signature_reproduced": cal["defect_signature_reproduced"],
            "usdjpy_divisor_measured": USDJPY_DIVISOR,
            "usdjpy_divisor_rederived": arch.get("divisor_reconciling_archive"),
            "fixed_lots_measured": FIXED_LOTS,
            "modal_lots_archive": arch.get("modal_lots"),
        },
        "cost_model": {
            "measured_cost_bps_round_trip": MEASURED_COST_BPS,
            "basis": "the programme's measured mean (NOT the flat 5 bps); charged on traded notional",
        },
        "variants": table,
        "k2_variants": list(K2_VARIANTS),
        "comparison_vs_baseline": comparison,
        "best_variant_net_of_cost": best_name,
        "best_variant_net_after_cost_usd": best_row["net_after_cost_usd"],
        "best_k2_variant_net_of_cost": k2_best,
        "any_k2_variant_beats_baseline_net_of_cost": any(
            comparison[n]["beats_baseline_net_of_cost"] for n in K2_VARIANTS),
        "signal_exit_rejection": {
            "g3_measured_test_net_after_cost_usd": -2706.9791278323783,
            "g3_rejected": True,
            "k2_verdict_on_signal_exit": ("CONFIRMED" if not comparison["K2-B signal_exit"]
                                          ["beats_baseline_net_of_cost"] else "REFUTED"),
            "k2_signal_exit_net_after_cost_usd": table["K2-B signal_exit"]["net_after_cost_usd"],
            "k2_baseline_net_after_cost_usd": base_row["net_after_cost_usd"],
        },
        "width_curve_diagnostic_only": width_curve(bars),
        "width_curve_note": (
            "DIAGNOSTIC, measured AFTER the pre-registration, to show the MECHANISM (turnover falls "
            "as the target widens). It is NOT used to select the shipped value — that was fixed at "
            "2R by the structural rule in WIDER_TP_ATR_MULT."
        ),
        "episodic_diagnostic_only": episodic_diagnostic(bars),
        "episodic_note": (
            "DIAGNOSTIC, NOT pre-registered and NOT shipped: an ENTRY guard (one trade per "
            "volatility expansion) rather than an exit. It exists to explain WHY no exit fixes the "
            "turnover — the gate oscillates, so a closed trade re-fires inside the same expansion. "
            "It was designed after the TEST window had been read, so it is not admissible as a "
            "pre-registered fix and is reported only."
        ),
        "buy_and_hold": {"all_2019_2024": bnh, "test_2023_2024": bnh_test},
        "baseline_test_net_usd": ev["baseline_test_net"],
        "baseline_test_result": {"total_return": ev["baseline_test_net"], "sharpe": None,
                                 "gate_passed": False},
        "specs": {
            name: {
                k: v for k, v in specs.items()
                if k != "respec"
            }
            for name, specs in [(n, ev["specs"][n]) for n in K2_VARIANTS]
        },
        "verdict": None,   # filled below
        "disclosure": DISCLOSURE,
        "mql5_compile": MQL5_COMPILE_NOTE,
        "owner_files": [
            "mql5/Apex_VolExpansion.mq5",
            "src/mql5bots/respec/k2_vol_expansion.py",
            "docs/FIX3_Apex_VolExpansion.md",
            "tests/test_fix3_vol_expansion.py",
            "out/wave_fix3/K2.json",
        ],
    }

    # overall verdict: the best K2 variant's verdict, unless NO variant beats the baseline
    if record["any_k2_variant_beats_baseline_net_of_cost"]:
        record["verdict"] = ev["specs"][k2_best]["verdict"]
        record["verdict_basis"] = "best K2 variant (%s) net of cost" % k2_best
    else:
        record["verdict"] = "still-losing"
        record["verdict_basis"] = (
            "NEITHER pre-registered variant beats the unmodified baseline NET OF COST — the "
            "turnover defect is not fixed by either exit; the bot remains still-losing."
        )

    if write:
        import json
        os.makedirs(os.path.dirname(RECORD_JSON), exist_ok=True)
        with open(RECORD_JSON, "w", encoding="utf-8") as fh:
            json.dump(record, fh, indent=2, sort_keys=True, default=float)
            fh.write("\n")
    return record


# ------------------------------------------------------------------------------ reporting


def _fmt(v: Optional[float], spec: str = "%.2f") -> str:
    return "NOT MEASURED" if v is None else (spec % v)


def main(argv: Optional[Sequence[str]] = None) -> int:
    import json
    rec = run_protocol(write=True)   # main() IS the recording call; the library default does not record
    print("=" * 100)
    print("K2 — Apex_VolExpansion (GBPJPY H1): the TURNOVER defect, re-measured NET OF COST")
    print("PORT over %d real H1 bars — NOT a Strategy Tester run" % rec["n_bars"])
    print("=" * 100)

    d = rec["defect_measured"]
    print("\nTHE MEASURED LEAD (G3's record, re-derived):")
    print("  baseline trades=%d  winners=%d  net_after_cost=%.2f"
          % (d["baseline_trades"], d["baseline_realised_winners"], d["baseline_net_after_cost_usd"]))
    print("  G3 take-profit trades=%d (x%.2f turnover)  winners=%d  net_after_cost=%.2f"
          % (d["g3_tp_1.5R_trades"], d["g3_tp_1.5R_turnover_multiple"],
             d["g3_tp_1.5R_realised_winners"], d["g3_tp_1.5R_net_after_cost_usd"]))

    print("\nVARIANT TABLE — each exit measured SEPARATELY, NET OF %.1f bps COST" % MEASURED_COST_BPS)
    print("  %-34s %7s %8s %8s %9s %11s %11s %8s %7s"
          % ("variant", "trades", "x-turn", "winners", "winrate", "net$", "net-cost$", "IR", "+yrs"))
    for name, v in rec["variants"].items():
        print("  %-34s %7d %8s %8d %9s %11.2f %11.2f %8s %4d/%d"
              % (name, v["trades"], _fmt(v["turnover_multiple_vs_baseline"], "%.2f"),
                 v["realised_winners"], _fmt(v["win_rate"], "%.3f"), v["realised_net_usd"],
                 v["net_after_cost_usd"], _fmt(v["information_ratio"], "%.3f"),
                 v["positive_years_realised"], v["n_years"]))

    print("\nCOMPARISON vs THE RECORDED BASELINE (net of cost):")
    for name, c in rec["comparison_vs_baseline"].items():
        print("  %-20s net-cost=%10.2f  gap=%10.2f  beats_baseline=%s  x-turnover=%.2f"
              % (name, c["net_after_cost_usd"], c["gap_to_baseline_usd"],
                 c["beats_baseline_net_of_cost"], c["turnover_multiple_vs_baseline"]))

    print("\nWIDTH CURVE (DIAGNOSTIC ONLY — the shipped value is the pre-registered 2R, not picked here):")
    for k, v in rec["width_curve_diagnostic_only"].items():
        print("  %-22s trades=%4d winners=%3d winrate=%s net-cost=%10.2f IR=%s"
              % (k, v["trades"], v["realised_winners"], _fmt(v["win_rate"], "%.3f"),
                 v["net_after_cost_usd"], _fmt(v["information_ratio"], "%.3f")))

    print("\nEPISODIC DIAGNOSTIC (DIAGNOSTIC ONLY, NOT pre-registered, NOT shipped — an ENTRY guard):")
    for k, v in rec["episodic_diagnostic_only"].items():
        print("  %-22s trades=%4d winners=%3d winrate=%s net-cost=%10.2f IR=%s +yrs=%d"
              % (k, v["trades"], v["realised_winners"], _fmt(v["win_rate"], "%.3f"),
                 v["net_after_cost_usd"], _fmt(v["information_ratio"], "%.3f"),
                 v["positive_years_realised"]))

    se = rec["signal_exit_rejection"]
    print("\nSIGNAL-EXIT REJECTION (verify or refute G3):")
    print("  G3 measured TEST net_after_cost = %.2f  (rejected)" % se["g3_measured_test_net_after_cost_usd"])
    print("  K2 signal_exit net_after_cost = %.2f  vs baseline %.2f"
          % (se["k2_signal_exit_net_after_cost_usd"], se["k2_baseline_net_after_cost_usd"]))
    print("  K2 verdict on G3's rejection: %s" % se["k2_verdict_on_signal_exit"])

    print("\nBEST VARIANT NET OF COST: %s  (%.2f)" % (rec["best_variant_net_of_cost"],
                                                      rec["best_variant_net_after_cost_usd"]))
    print("ANY K2 VARIANT BEATS THE BASELINE NET OF COST: %s"
          % rec["any_k2_variant_beats_baseline_net_of_cost"])
    print("VERDICT: %s" % rec["verdict"])
    print("  basis: %s" % rec["verdict_basis"])
    print("record written to %s" % RECORD_JSON)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
