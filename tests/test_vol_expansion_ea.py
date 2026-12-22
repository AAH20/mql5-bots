"""
TDD contract for the Vol-Expansion EA (.mq5) — fleet bot #7.

Written BEFORE mql5/Apex_VolExpansion.mq5 exists. MetaEditor is not on the fleet's normal
test path, so this suite binds the .mq5 to its tested Python reference
(src/mql5bots/vol_expansion.py) the only way available (see harness/parity.py):

  1. STRUCTURAL parity — every mandatory INVARIANT/handler, a single OrderSend behind the
     SendEntry() wrapper, a BOOK-REF provenance line;
  2. NUMERIC parity — the strategy constants (lookback, vol_window, vol_gate_mult, atr_mult)
     and the fleet risk caps are READ OUT OF THE .mq5 SOURCE and must equal the reference's;
  3. BOUND parity — the EA's parameter bounds must equal the reference's, so the EA can never
     accept a lookback/vol_window/gate the reference rejects;
  4. BEHAVIOURAL parity — a Python MIRROR of the .mq5's volatility engine (ATR over the last
     `lookback` closed bars seeded from that window's first OPEN, median of the trailing
     `vol_window` ATR samples as the baseline, gate = vol_gate_mult x baseline, direction from
     the last CLOSED bar's body, stop at atr_mult x ATR) driven by the constants extracted
     from the source must reproduce VolExpansion.on_bar() exactly — action, stop AND size,
     bar for bar, on fixtures where the gate fires in BOTH directions. Agreement on a series
     of holds would prove nothing, so every mirror test asserts entries actually occurred;
  5. HONESTY — the header must state the MEASURED result on the pinned fixture plainly, and a
     real run_e2e() must reproduce it. No tuning, no profitability claim.

The mirror is not the EA. It is a translation of the EA's source-level algorithm, and the
constant extraction is what keeps the two honest about the same numbers.

Run: pytest tests/test_vol_expansion_ea.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import os
import re
import tempfile
from typing import Dict, List, Optional, Sequence

import pytest

from harness.evaluate import run_e2e
from harness.market import golden_bars, make_bars
from harness.parity import RiskLimitMismatch, check_ea
from mql5bots import vol_expansion as ve_module
from mql5bots.core import AccountState, Bar, RiskLimits, position_size
from mql5bots.vol_expansion import VolExpansion

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EA_PATH = os.path.join(REPO_ROOT, "mql5", "Apex_VolExpansion.mq5")

REFERENCE = VolExpansion()
REFERENCE_LIMITS = {
    "max_risk_per_trade": REFERENCE.limits.max_risk_per_trade,
    "max_drawdown": REFERENCE.limits.max_drawdown,
    "max_daily_loss": REFERENCE.limits.max_daily_loss,
    "max_positions": REFERENCE.limits.max_positions,
    "max_lot": REFERENCE.limits.max_lot,
}

EQUITY = 10_000.0


def _source() -> str:
    with open(EA_PATH, "r", encoding="utf-8") as fh:
        return fh.read()


def _input_double(src: str, name: str) -> float:
    m = re.search(r"input\s+double\s+%s\s*=\s*([0-9.]+)\s*;" % re.escape(name), src)
    assert m is not None, "EA must declare input double %s" % name
    return float(m.group(1))


def _input_int(src: str, name: str) -> int:
    m = re.search(r"input\s+int\s+%s\s*=\s*([0-9]+)\s*;" % re.escape(name), src)
    assert m is not None, "EA must declare input int %s" % name
    return int(m.group(1))


def _define(src: str, name: str) -> float:
    m = re.search(r"#define\s+%s\s+([0-9.]+)" % re.escape(name), src)
    assert m is not None, "EA must #define %s" % name
    return float(m.group(1))


# ---------------------------------------------------------------- structural parity


def test_ea_source_exists():
    assert os.path.exists(EA_PATH), "mql5/Apex_VolExpansion.mq5 has not been written yet"


def test_ea_passes_the_parity_gate():
    """Every INVARIANT/handler present, OrderSend behind SendEntry(), caps <= reference."""
    assert check_ea(EA_PATH, reference_limits=REFERENCE_LIMITS) == []


def test_ea_routes_every_order_send_through_sendentry():
    src = _source()
    assert "OrderSend(" in src
    assert "SendEntry(" in src
    # Exactly one OrderSend call, and it is the one inside SendEntry(). Nothing else may
    # place an order.
    assert src.count("OrderSend(") == 1, "the EA must have exactly one OrderSend call site"


def test_ea_carries_a_book_ref_provenance_line():
    assert re.search(r"//\s*BOOK-REF:\s*\S+", _source()) is not None


def test_ea_declares_the_required_handlers():
    src = _source()
    for handler in ("int OnInit(", "void OnTick(", "void OnDeinit("):
        assert handler in src, "missing required handler %s" % handler


def test_ea_carries_every_mandatory_invariant_marker():
    src = _source()
    for inv in ("no-martingale", "risk-gate", "stop-always", "no-fabricated-metrics",
                "deinit-cleanup", "risk-limits-inputs", "provenance"):
        assert ("INVARIANT: %s" % inv) in src, "missing INVARIANT marker: %s" % inv


def test_ea_has_no_hardcoded_risk_cap_in_its_logic():
    """The five caps are INPUTS; the reference's numbers live in the input block only."""
    src = _source()
    for name in ("InpMaxRiskPerTrade", "InpMaxDrawdown", "InpMaxDailyLoss",
                 "InpMaxPositions", "InpMaxLot"):
        assert re.search(r"input\s+(?:double|int)\s+%s\s*=" % re.escape(name), src), \
            "%s must be an input" % name


# ---------------------------------------------------------------- numeric + bound parity


def test_strategy_constants_match_the_python_reference():
    src = _source()
    ref = REFERENCE.params()
    assert _input_int(src, "InpLookback") == int(ref["lookback"])
    assert _input_int(src, "InpVolWindow") == int(ref["vol_window"])
    assert _input_double(src, "InpVolGateMult") == pytest.approx(ref["vol_gate_mult"])
    assert _input_double(src, "InpAtrMult") == pytest.approx(ref["atr_mult"])


def test_risk_caps_match_the_frozen_risk_limits():
    src = _source()
    lim = RiskLimits()
    assert _input_double(src, "InpMaxRiskPerTrade") == pytest.approx(lim.max_risk_per_trade)
    assert _input_double(src, "InpMaxDrawdown") == pytest.approx(lim.max_drawdown)
    assert _input_double(src, "InpMaxDailyLoss") == pytest.approx(lim.max_daily_loss)
    assert _input_int(src, "InpMaxPositions") == lim.max_positions
    assert _input_double(src, "InpMaxLot") == pytest.approx(lim.max_lot)


def test_ea_does_not_widen_the_risk_cap():
    """A cap above the reference's must be impossible to ship (RiskLimitMismatch, not a pass)."""
    src = _source()
    wide = src.replace("input double InpMaxRiskPerTrade = 0.01;",
                       "input double InpMaxRiskPerTrade = 0.50;")
    assert wide != src, "fixture replacement must actually change the source"
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "Wide_VolExpansion.mq5")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(wide)
        with pytest.raises(RiskLimitMismatch):
            check_ea(path, reference_limits=REFERENCE_LIMITS)


def test_parameter_bounds_match_the_python_reference():
    """The EA must not accept a parameter the reference refuses (or vice versa)."""
    src = _source()
    assert _define(src, "LOOKBACK_MIN") == ve_module._MIN_LOOKBACK
    assert _define(src, "LOOKBACK_MAX") == ve_module._MAX_LOOKBACK
    assert _define(src, "VOL_WINDOW_MIN") == ve_module._MIN_VOL_WINDOW
    assert _define(src, "VOL_WINDOW_MAX") == ve_module._MAX_VOL_WINDOW
    assert _define(src, "GATE_MIN") == pytest.approx(ve_module._MIN_GATE)
    assert _define(src, "GATE_MAX") == pytest.approx(ve_module._MAX_GATE)
    assert _define(src, "ATR_MULT_MIN") == pytest.approx(ve_module._MIN_ATR_MULT)
    assert _define(src, "ATR_MULT_MAX") == pytest.approx(ve_module._MAX_ATR_MULT)


def test_every_parameter_is_validated_in_oninit():
    body = _source().split("int OnInit()", 1)[1].split("void OnDeinit(", 1)[0]
    for bound in ("LOOKBACK_MIN", "LOOKBACK_MAX", "VOL_WINDOW_MIN", "VOL_WINDOW_MAX",
                  "GATE_MIN", "GATE_MAX", "ATR_MULT_MIN", "ATR_MULT_MAX"):
        assert bound in body, "OnInit must validate against %s" % bound
    assert "INIT_PARAMETERS_INCORRECT" in body


# ---------------------------------------------------------------- algorithm structure


def test_ea_defines_the_volatility_engine_helpers():
    src = _source()
    assert re.search(r"double\s+AtrOf\s*\(", src), "EA must define AtrOf()"
    assert re.search(r"double\s+MedianOf\s*\(", src), "EA must define MedianOf()"
    assert re.search(r"bool\s+VolatilityGate\s*\(", src), "EA must define VolatilityGate()"


def test_atr_is_seeded_from_the_window_open_like_the_reference():
    """Python `_atr` seeds prev_close from window[0].open; the EA must do the same so the two
    compute the same number rather than 'the same indicator'."""
    src = _source()
    sig = re.search(r"double\s+AtrOf\s*\((.{0,400}?)\)\s*\n\s*\{", src, re.S)
    assert sig is not None, "AtrOf() must be an explicit bar-window function"
    assert "&open[]" in sig.group(1) and "&close[]" in sig.group(1), \
        "AtrOf() must take the OPEN and CLOSE windows, not just high/low"
    assert re.search(r"double\s+prevClose\s*=\s*open\[\s*first\s*\]\s*;", src), \
        "the ATR seed must be the window's first OPEN"


def test_the_baseline_is_the_median_of_the_trailing_window():
    src = _source()
    assert re.search(r"baseline\s*=\s*MedianOf\s*\(\s*baselineSamples\s*\)\s*;", src), \
        "the baseline must be the median of the rolling ATR samples"
    # the current sample is the LAST of the window and is excluded from the baseline
    assert re.search(r"currentAtr\s*=\s*AtrOf\s*\(", src)


def test_the_gate_requires_expansion_and_only_reads_closed_bars():
    src = _source()
    assert re.search(r"currentAtr\s*<=\s*threshold", src), \
        "entry must require current ATR ABOVE the gate"
    assert re.search(r"threshold\s*=\s*InpVolGateMult\s*\*\s*baseline\s*;", src), \
        "threshold must be vol_gate_mult x baseline"
    # closed bars only: start index 1
    for fn in ("CopyHigh", "CopyLow", "CopyOpen", "CopyClose"):
        assert re.search(r"%s\s*\(\s*_Symbol\s*,\s*InpTimeframe\s*,\s*1\s*," % fn, src), \
            "%s must read closed bars (start index 1), never the forming bar" % fn


def test_direction_comes_from_the_last_closed_bars_body():
    src = _source()
    assert re.search(r"barClose\s*-\s*barOpen", src) or re.search(r"body\s*=\s*barClose\s*-\s*barOpen", src), \
        "the EA must take direction from the last closed bar's BODY"
    # up body -> buy at ASK with the stop BELOW; down body -> sell at BID with the stop ABOVE
    assert re.search(r"close\s*-\s*stopDistance", src), "long stop must sit below entry"
    assert re.search(r"close\s*\+\s*stopDistance", src), "short stop must sit above entry"
    assert re.search(r"ORDER_TYPE_BUY", src) and re.search(r"ORDER_TYPE_SELL", src)


def test_ea_sizes_by_risk_and_clamps_to_the_declared_cap():
    """R3: the raw risk size is clamped to InpMaxLot AND capped by available margin."""
    src = _source()
    assert re.search(r"RiskBasedLots\s*\(", src), "the EA must size entries by risk"
    assert re.search(r"MathMin\s*\(\s*[A-Za-z_]\w*\s*,\s*InpMaxLot\s*\)", src), \
        "the risk size must be clamped to InpMaxLot"
    assert re.search(r"InpMaxRiskPerTrade", src)
    assert re.search(r"OrderCalcMargin\s*\(", src), \
        "the margin cap must use the broker's own engine"
    assert re.search(r"ACCOUNT_LEVERAGE", src) or re.search(r"ACCOUNT_MARGIN_FREE", src), \
        "the margin cap must read the account"
    assert re.search(r"MathMin\s*\(\s*lots\s*,\s*MarginCapLots\s*\(", src), \
        "the margin cap must actually bound the size"


def test_ea_never_sends_a_naked_entry():
    """SendEntry() refuses lots<=0 or a non-positive stop price on the entry path."""
    src = _source()
    assert re.search(r"if\s*\(\s*lots\s*<=\s*0\.0\s*\|\|\s*stopPrice\s*<=\s*0\.0\s*\)", src), \
        "SendEntry must refuse a zero size or a zero stop"
    assert "req.sl           = stopPrice;" in src or re.search(r"req\.sl\s*=\s*stopPrice\s*;", src)
    assert re.search(r"res\.retcode\s*!=\s*TRADE_RETCODE_DONE", src), \
        "the send result must be CHECKED, not assumed"


def test_the_hard_gate_and_the_position_cap_run_before_any_entry():
    body = _source().split("void OnTick()", 1)[1]
    gate_at = body.find("RiskGateBlocks()")
    entry_at = body.find("SendEntry(")
    assert gate_at != -1, "OnTick must consult the hard risk gate"
    assert entry_at != -1, "OnTick must place entries through SendEntry()"
    assert gate_at < entry_at, "the gate must be consulted BEFORE any entry is proposed"
    assert re.search(r"InpMaxPositions", body), "the max-positions input must gate entries"


def test_ea_has_no_unbounded_loop_and_no_long_sleep():
    from harness.mq5_lint import lint_mq5
    assert lint_mq5(EA_PATH) == [], "the fleet's static linter must pass"


# ---------------------------------------------------------------- honesty gate


def test_header_states_the_measured_pinned_fixture_result_plainly():
    """The reference takes ZERO trades at the default gate on the pinned fixture — an
    unmeasurable result. The header must say so rather than imply an edge."""
    src = _source()
    lowered = src.lower()
    assert "0 trades" in lowered or "zero trades" in lowered, \
        "the header must state the measured trade count (0) plainly"
    assert re.search(r"not\s+tuned|never\s+tuned|deliberately\s+not\s+tuned", lowered), \
        "the header must state the fixture was not tuned against"
    assert "not a profitability claim" in lowered or "no profitability claim" in lowered \
        or "not an edge" in lowered, "the header must not present itself as an edge"


def test_a_real_run_reproduces_the_figures_the_header_quotes():
    """The header's numbers are a claim; this is the run that backs it."""
    res = run_e2e(VolExpansion, golden_bars())
    assert res.errors == []
    assert res.risk_breaches == 0
    assert res.trades == 0, "the pinned fixture result the header quotes is 0 trades"
    assert res.metrics["total_return"] == pytest.approx(0.0)
    assert res.metrics["max_drawdown"] == pytest.approx(0.0)
    # zero trades means the risk/variance metrics are UNMEASURABLE, not zero: the harness
    # must report None rather than a plausible number.
    assert res.metrics["hit_rate"] is None
    assert res.metrics["sharpe"] is None


def test_ea_hardcodes_no_performance_constant():
    src = _source()
    for pat in (r"\bsharpe\s*=\s*-?\d+\.\d+",
                r"\bwin_?rate\s*=\s*\d+\.\d+",
                r"\blatency\s*=\s*\d+\.\d+",
                r"\bprofit\s*=\s*\d+\.\d+"):
        assert re.search(pat, src, re.IGNORECASE) is None, \
            "hardcoded performance constant: %s" % pat


def test_ea_implements_on_deinit_cleanup():
    src = _source()
    body = src.split("void OnDeinit(", 1)[1]
    assert "PrintFormat" in body or "Print(" in body, "OnDeinit must report its teardown"
    assert "INVARIANT: deinit-cleanup" in src


# ---------------------------------------------------------------- behavioural parity (mirror)


def _mirror_atr(high: Sequence[float], low: Sequence[float], open_: Sequence[float],
                close: Sequence[float], end_index: int, period: int) -> float:
    """Python translation of the EA's AtrOf(): mean true range over `period` bars ending at
    `end_index`, seeded from the first bar's OPEN (exactly as src/mql5bots/vol_expansion._atr
    seeds from window[0].open)."""
    first = end_index - period + 1
    if first < 0:
        raise ValueError("not enough bars for an ATR window")
    total = 0.0
    prev_close = open_[first]
    for i in range(first, end_index + 1):
        total += max(high[i] - low[i], abs(high[i] - prev_close), abs(low[i] - prev_close))
        prev_close = close[i]
    return total / float(period)


def _mirror_median(values: Sequence[float]) -> float:
    n = len(values)
    if n == 0:
        return 0.0
    ordered = sorted(values)
    mid = n // 2
    if n % 2 == 1:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def _mirror_decision(series: Sequence[Bar], lookback: int, vol_window: int,
                     vol_gate_mult: float, atr_mult: float,
                     equity: float = EQUITY) -> Dict[str, Optional[float]]:
    """Python translation of the EA's OnTick decision path, constants supplied by the caller."""
    need = lookback + vol_window
    if len(series) < need:
        return {"action": "hold", "reason": "warming up", "stop": None, "lots": None}
    window = list(series[-need:])
    high = [b.high for b in window]
    low = [b.low for b in window]
    open_ = [b.open for b in window]
    close = [b.close for b in window]

    current_atr = _mirror_atr(high, low, open_, close, need - 1, lookback)
    samples = [_mirror_atr(high, low, open_, close, need - vol_window + j, lookback)
               for j in range(vol_window - 1)]
    baseline = _mirror_median(samples) if samples else current_atr
    threshold = vol_gate_mult * baseline

    if baseline <= 0.0 or current_atr <= 0.0:
        return {"action": "hold", "reason": "no volatility estimate", "stop": None, "lots": None}
    if current_atr <= threshold:
        return {"action": "hold", "reason": "volatility not expanding", "stop": None, "lots": None}

    stop_distance = atr_mult * current_atr
    if stop_distance <= 0.0:
        return {"action": "hold", "reason": "zero stop distance", "stop": None, "lots": None}

    bar = series[-1]
    body = bar.close - bar.open
    if body > 0.0:
        lots = min(position_size(equity, REFERENCE.limits.max_risk_per_trade, stop_distance),
                   float(REFERENCE.limits.max_lot))
        if lots <= 0.0:
            return {"action": "hold", "reason": "size rounds to zero", "stop": None, "lots": None}
        return {"action": "buy", "reason": "volatility expansion, up body",
                "stop": bar.close - stop_distance, "lots": lots}
    if body < 0.0:
        lots = min(position_size(equity, REFERENCE.limits.max_risk_per_trade, stop_distance),
                   float(REFERENCE.limits.max_lot))
        if lots <= 0.0:
            return {"action": "hold", "reason": "size rounds to zero", "stop": None, "lots": None}
        return {"action": "sell", "reason": "volatility expansion, down body",
                "stop": bar.close + stop_distance, "lots": lots}
    return {"action": "hold", "reason": "no directional body", "stop": None, "lots": None}


def _source_params() -> Dict[str, float]:
    """The mirror's constants, READ OUT OF THE .mq5 — not typed in here."""
    src = _source()
    return {"lookback": _input_int(src, "InpLookback"),
            "vol_window": _input_int(src, "InpVolWindow"),
            "vol_gate_mult": _input_double(src, "InpVolGateMult"),
            "atr_mult": _input_double(src, "InpAtrMult")}


def _walk(bars: Sequence[Bar], lookback: int, vol_window: int,
          vol_gate_mult: float, atr_mult: float):
    """Drive the reference and the mirror over one bar series. One open position at a time,
    exactly as the reference does."""
    strategy = VolExpansion(lookback=lookback, vol_window=vol_window,
                            vol_gate_mult=vol_gate_mult, atr_mult=atr_mult)
    history: List[Bar] = []
    counts = {"buy": 0, "sell": 0, "hold": 0}
    for bar in bars:
        account = AccountState(balance=EQUITY, equity=EQUITY, day_start_equity=EQUITY)
        ref = strategy.on_bar(bar, history, account)
        mirror = _mirror_decision(list(history) + [bar], lookback, vol_window,
                                  vol_gate_mult, atr_mult)
        counts[ref.action] = counts.get(ref.action, 0) + 1
        context = "bar %s ref=%s mirror=%s" % (bar.time, ref.action, mirror["action"])
        assert mirror["action"] == ref.action, \
            "mirror and reference disagree on direction: %s (%s)" % (context, ref.reason)
        if ref.action in ("buy", "sell"):
            assert mirror["stop"] == pytest.approx(ref.stop, rel=1e-12, abs=1e-12), \
                "mirror and reference disagree on the stop: %s" % context
            assert mirror["lots"] == pytest.approx(ref.lots, rel=1e-12, abs=1e-12), \
                "mirror and reference disagree on the size: %s" % context
        history.append(bar)
    return counts


def _source_driven_counts(bars: Sequence[Bar]):
    p = _source_params()
    return _walk(bars, int(p["lookback"]), int(p["vol_window"]),
                 p["vol_gate_mult"], p["atr_mult"])


def test_source_driven_mirror_matches_the_reference_where_the_gate_fires():
    """Default source constants on the shock fixture: the gate fires in BOTH directions."""
    counts = _source_driven_counts(make_bars(n=400, seed=424242, regime="shock"))
    assert counts["buy"] > 0 and counts["sell"] > 0, \
        "the fixture must produce entries in both directions or this proves nothing: %r" % counts
    assert counts["hold"] > 0


def test_source_driven_mirror_matches_the_reference_on_the_evolution_fixture():
    counts = _source_driven_counts(make_bars(n=400, seed=11, regime="mixed"))
    assert counts["buy"] + counts["sell"] > 0, "no entries on this fixture: %r" % counts


def test_mirror_matches_the_reference_with_fast_parameters():
    """A second parameter set, so the agreement is not a property of one constant tuple."""
    fast = dict(lookback=5, vol_window=20, vol_gate_mult=1.5, atr_mult=1.5)
    counts = _walk(make_bars(n=300, seed=7, regime="chop"), **fast)
    assert counts["buy"] > 0 and counts["sell"] > 0, \
        "the fixture must produce entries in both directions: %r" % counts


def _flat_bars(count: int, price: float = 100.0, rng: float = 0.2) -> List[Bar]:
    """`count` bars of a CONSTANT small true range — a low-volatility baseline."""
    return [Bar(time=1_000_000 + i * 3600, open=price, high=price + rng / 2.0,
                low=price - rng / 2.0, close=price, tick_volume=100.0)
            for i in range(count)]


def _expansion_bar(time: int, direction: str, price: float = 100.0,
                   span: float = 5.0) -> Bar:
    """One bar whose range (and thus ATR) is many times the flat baseline."""
    if direction == "up":
        return Bar(time=time, open=price, high=price + span, low=price,
                   close=price + span, tick_volume=1000.0)
    return Bar(time=time, open=price + span, high=price + span, low=price,
               close=price, tick_volume=1000.0)


def test_mirror_is_silent_on_flat_volatility_and_fires_on_expansion():
    """The trigger is the ATR statistic: a directional body on FLAT volatility must hold."""
    flat = _flat_bars(100)
    p = _source_params()
    quiet = _flat_bars(100)
    quiet[-1] = Bar(time=quiet[-1].time, open=100.0, high=100.2, low=100.0, close=100.1,
                    tick_volume=100.0)
    quiet_counts = _source_driven_counts(quiet)
    assert quiet_counts["buy"] == 0 and quiet_counts["sell"] == 0, \
        "flat volatility must not fire even with a directional body: %r" % quiet_counts

    for direction, expected in (("up", "buy"), ("down", "sell")):
        bars = list(flat) + [_expansion_bar(flat[-1].time + 3600, direction)]
        p = _source_params()
        counts = _walk(bars, int(p["lookback"]), int(p["vol_window"]),
                       p["vol_gate_mult"], p["atr_mult"])
        assert counts[expected] == 1, \
            "an ATR expansion with a %s body must produce exactly one %s: %r" \
            % (direction, expected, counts)


def test_the_reference_itself_puts_the_stop_at_atr_mult_times_atr():
    """Bound sanity on the mirror's stop: long stop = close - atr_mult x current ATR."""
    bar = _expansion_bar(1_000_000 + 3600, "up")
    history = _flat_bars(100)
    account = AccountState(balance=EQUITY, equity=EQUITY, day_start_equity=EQUITY)
    decision = VolExpansion().on_bar(bar, history, account)
    assert decision.action == "buy"
    mirrored = _mirror_decision(history + [bar], 14, 60, 1.5, 1.5)
    assert mirrored["action"] == "buy"
    assert mirrored["stop"] == pytest.approx(decision.stop, rel=1e-12, abs=1e-12)
    assert mirrored["lots"] == pytest.approx(decision.lots, rel=1e-12, abs=1e-12)
    assert decision.stop < bar.close, "a long's stop must sit BELOW the entry"
    assert decision.lots == pytest.approx(float(REFERENCE.limits.max_lot)), \
        "the clamp must actually bind on this fixture, or this test is vacuous"
