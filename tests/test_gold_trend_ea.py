"""
TDD contract for the GoldTrend EA: `mql5/Apex_GoldTrend.mq5` and the registered
`gold_trend` reference in `src/mql5bots/gold_trend.py`.

Written BEFORE the EA (iron law). This host can COMPILE a .mq5 (Wine + metaeditor64.exe)
but cannot RUN one, so the contract is enforced against the source: the mechanism the frozen
Python reference defines has to be structurally visible in the MQL5, not merely asserted in
prose.

WHAT THIS FILE PINS
  1. FLEET CONFORMANCE - the EA carries every mandatory INVARIANT marker, every handler and a
     BOOK-REF line, keeps OrderSend inside SendEntry(), and checks the retcode.
  2. THE CLEAN EXPERIMENT - this is the SIGNAL-vs-INSTRUMENT bot: the SAME unfiltered Donchian
     breakout as the fleet reference, held fixed, applied to XAUUSD on H4. The mechanism must
     stay parametrically identical to `gold_trend.py`, so the EA must expose exactly the
     module's two parameters (`lookback`, `atr_mult`) with the same defaults and bounds.
  3. THE SIGN - a close above the highest high of the prior `lookback` bars is a BUY with the
     stop `atr_mult` x ATR BELOW entry; a close below the lowest low is a SELL with the stop
     ABOVE entry.
  4. RISK DISCIPLINE - the hard gate is consulted before any entry; every cap is an INPUT;
     sizing is clamped to `InpMaxLot` AND to available margin; no entry without a stop.
  5. THE INSTRUMENT IS AN INPUT - XAUUSD is the default of `InpSymbol`, never a literal in the
     trade request's symbol field.

These tests are static, and they say so. They cannot prove the EA trades correctly at runtime;
they prove the mechanism and the fleet invariants are present and that a regression to a
filtered/confounded signal, a hardcoded symbol, or a naked entry is caught.

Run: /usr/bin/python3 -m pytest tests/test_gold_trend_ea.py -q
"""
from __future__ import annotations

import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from harness.parity import (  # noqa: E402  (path bootstrap must run first)
    REQUIRED_HANDLERS,
    REQUIRED_INVARIANTS,
    check_ea,
    discover_eas,
)
from harness.market import make_bars  # noqa: E402
from mql5bots import registry  # noqa: E402
from mql5bots.gold_trend import GoldTrend  # noqa: E402  (frozen reference)

MQL5_DIR = os.path.join(ROOT, "mql5")
EA_PATH = os.path.join(MQL5_DIR, "Apex_GoldTrend.mq5")
GT = "gold_trend"


# --------------------------------------------------------------------------- helpers


def _read(path: str = EA_PATH) -> str:
    """Read the EA source. A missing EA is a FAILURE, not a skip.

    Asserting existence keeps the RED an AssertionError (the file is the deliverable) rather
    than an opaque FileNotFoundError from open().
    """
    assert os.path.isfile(path), "the EA source has not been written yet: %s" % path
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def _block(src: str, header_pattern: str) -> str:
    """Return the brace-delimited body that follows `header_pattern`."""
    match = re.search(header_pattern, src)
    assert match is not None, "no branch matching %r" % header_pattern
    open_brace = src.index("{", match.end())
    between = src[match.end():open_brace]
    assert between.strip() == "", "branch %r must open a braced block" % header_pattern
    depth = 0
    for i in range(open_brace, len(src)):
        ch = src[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return src[open_brace + 1:i]
    raise AssertionError("unbalanced braces after %r" % header_pattern)


def _function(src: str, signature: str) -> str:
    """Body of the function introduced by `signature` (which includes the open paren)."""
    return _block(src, re.escape(signature) + r"[^)]*\)")


def _span(src: str, signature: str):
    """(start, end) of the whole function introduced by `signature`, braces included."""
    match = re.search(re.escape(signature) + r"[^)]*\)", src)
    assert match is not None, "no function matching %r" % signature
    open_brace = src.index("{", match.end())
    depth = 0
    for i in range(open_brace, len(src)):
        if src[i] == "{":
            depth += 1
        elif src[i] == "}":
            depth -= 1
            if depth == 0:
                return match.start(), i + 1
    raise AssertionError("unbalanced braces after %r" % signature)


def _bars(n: int = 200, seed: int = 7004, regime: str = "trend"):
    """The harness' `trend` regime is the TRENDING asset gold is standing in for."""
    return make_bars(n=n, seed=seed, regime=regime)


# --------------------------------------------------------------------------- (1) fleet conformance


def test_the_ea_source_exists():
    assert os.path.isfile(EA_PATH), "Apex_GoldTrend.mq5 is missing: %s" % EA_PATH


def test_the_ea_is_discovered_by_the_parity_harness():
    """Discovery is never a hardcoded list - a new file must appear in it."""
    assert EA_PATH in discover_eas(MQL5_DIR)


def test_the_ea_passes_the_static_mql5_gate():
    from tools.check_mql5 import check_file

    assert check_file(EA_PATH) == []


def test_the_ea_passes_the_parity_gate():
    assert check_ea(EA_PATH) == []


def test_the_ea_declares_a_cap_the_reference_accepts():
    """The shipped EA's declared risk caps must survive the parity comparison against the
    frozen Python reference's own RiskLimits."""
    limits = GoldTrend().limits
    ref = {
        "max_risk_per_trade": limits.max_risk_per_trade,
        "max_drawdown": limits.max_drawdown,
        "max_daily_loss": limits.max_daily_loss,
        "max_lot": limits.max_lot,
        "max_positions": limits.max_positions,
    }
    assert check_ea(EA_PATH, reference_limits=ref) == []


@pytest.mark.parametrize("invariant", REQUIRED_INVARIANTS)
def test_declares_every_required_invariant(invariant):
    assert ("INVARIANT: %s" % invariant) in _read()


@pytest.mark.parametrize("handler", REQUIRED_HANDLERS)
def test_defines_every_required_handler(handler):
    assert handler in _read(), "missing required handler %r" % handler


# --------------------------------------------------------------------------- (2) clean experiment


def test_exposes_the_same_parameters_as_the_python_module():
    """The mechanism must stay parametrically identical to gold_trend.py: the signal under
    test is `lookback` + `atr_mult` and nothing else. A filter would need a third input."""
    src = _read()
    assert re.search(r"input\s+int\s+InpLookback\s*=", src)
    assert re.search(r"input\s+double\s+InpAtrMult\s*=", src)
    # The two reference params map one-to-one onto the two inputs above.
    assert set(GoldTrend().params()) == {"lookback", "atr_mult"}


def test_the_defaults_match_the_python_module():
    src = _read()
    ref = GoldTrend()
    lookback = re.search(r"input\s+int\s+InpLookback\s*=\s*(\d+)\s*;", src)
    atr_mult = re.search(r"input\s+double\s+InpAtrMult\s*=\s*([0-9.]+)\s*;", src)
    assert lookback is not None and atr_mult is not None
    assert int(lookback.group(1)) == int(ref.params()["lookback"])
    assert abs(float(atr_mult.group(1)) - float(ref.params()["atr_mult"])) < 1e-9


def test_the_channel_is_highest_high_and_lowest_low_over_the_prior_lookback_bars():
    """Donchian: the channel is max(high) / min(low) of the PRIOR `lookback` bars, and the
    breakout is tested on the last CLOSED bar (index 1), never the forming one."""
    src = _read()
    chan = _function(src, "bool ComputeChannel(")
    assert "CopyHigh(" in chan and "CopyLow(" in chan, "the channel needs high/low history"
    assert "InpLookback" in chan, "the channel window is the lookback input"
    assert re.search(r"CopyHigh\(\s*[^,]+,\s*[^,]+,\s*2\s*,", chan), \
        "the channel must start at bar 2 so the tested bar (1) is excluded from its own channel"
    assert re.search(r"iClose\(\s*[^,]+,\s*[^,]+,\s*1\s*\)", src), \
        "the breakout is tested on the last CLOSED bar (index 1)"


def test_the_stop_sits_beyond_entry_on_the_correct_side():
    """BUY stop BELOW entry (close - distance); SELL stop ABOVE entry (close + distance)."""
    src = _read()
    up = _block(src, r"if\s*\(\s*close\s*>\s*highestHigh\s*\)")
    down = _block(src, r"if\s*\(\s*close\s*<\s*lowestLow\s*\)")
    assert re.search(r"sl\s*=\s*close\s*-\s*stopDistance", up), \
        "a long's stop must sit BELOW the breakout close"
    assert re.search(r"sl\s*=\s*close\s*\+\s*stopDistance", down), \
        "a short's stop must sit ABOVE the breakout close"
    assert "ORDER_TYPE_BUY" in up and "ORDER_TYPE_SELL" in down, \
        "strength is BOUGHT and weakness SOLD - the unfiltered breakout"


def test_lookback_and_atr_mult_bounds_are_enforced_in_oninit():
    """The reference rejects lookback outside [5, 200] and atr_mult outside [0.1, 10.0]."""
    src = _read()
    oninit = _function(src, "int OnInit(")
    assert "InpLookback" in oninit and "InpAtrMult" in oninit
    assert "INIT_PARAMETERS_INCORRECT" in oninit
    assert re.search(r"InpLookback\s*<\s*5\b", src) and re.search(r"InpLookback\s*>\s*200\b", src)
    assert re.search(r"InpAtrMult\s*<\s*0\.1\b", src) and re.search(r"InpAtrMult\s*>\s*10\.0\b", src)


def test_the_python_reference_is_registered_and_roundtrips():
    found = registry.all_strategies()
    assert GT in found, "gold_trend must register itself via @register"
    s = found[GT]()
    p = dict(s.params())
    assert p, "params() must expose a search space"
    s.set_params(p)
    assert s.params() == p


def test_python_reference_still_fires_buy_above_and_sell_below():
    """The sign the EA mirrors: buy strength, sell weakness, no filter."""
    from mql5bots.core import AccountState, Bar

    hist = _bars(60)
    hi = max(b.high for b in hist[-10:])
    lo = min(b.low for b in hist[-10:])
    acct = AccountState(balance=10_000.0, equity=10_000.0, day_start_equity=10_000.0)
    s = GoldTrend(lookback=10, atr_mult=1.5)
    up = Bar(time=hist[-1].time + 3600, open=hist[-1].close, high=hi * 1.03,
             low=hist[-1].close, close=hi * 1.03)
    down = Bar(time=hist[-1].time + 3600, open=hist[-1].close, high=hist[-1].close,
               low=lo * 0.97, close=lo * 0.97)
    assert s.on_bar(up, hist, acct).action == "buy"
    assert s.on_bar(down, hist, acct).action == "sell"


# --------------------------------------------------------------------------- (3) risk discipline


def test_symbol_is_an_input_and_never_hardcoded_in_the_trade_request():
    src = _read()
    assert re.search(r'input\s+string\s+InpSymbol\s*=\s*"XAUUSD"', src), \
        "the instrument must be an input defaulting to XAUUSD"
    assert re.search(r"req\.symbol\s*=\s*InpSymbol\s*;", src), \
        "the trade request's symbol must come from the input, not a literal"
    # The sent request must not carry `_Symbol` in its symbol field either.
    send = _function(src, "bool SendEntry(")
    assert "req.symbol" in send and "InpSymbol" in send


def test_risk_caps_are_inputs_not_constants():
    src = _read()
    for name in ("InpMaxRiskPerTrade", "InpMaxDrawdown", "InpMaxDailyLoss",
                 "InpMaxPositions", "InpMaxLot"):
        assert re.search(r"input\s+\w+\s+%s\s*=" % name, src), "%s must be an input" % name


def test_sizing_clamps_to_the_declared_max_lot_and_to_available_margin():
    src = _read()
    risk = _function(src, "double RiskBasedLots(")
    assert "InpMaxLot" in risk, "the proposal must be clamped to the declared max lot"
    assert "MathMin(" in risk
    assert "MarginCapLots(" in risk, "sizing must be capped by available margin"
    cap = _function(src, "double MarginCapLots(")
    assert "OrderCalcMargin(" in cap, "the margin cap must use the broker's own calculation"
    assert "ACCOUNT_MARGIN_FREE" in cap or "ACCOUNT_LEVERAGE" in cap


def test_send_entry_refuses_a_zero_stop_or_zero_volume():
    send = _function(_read(), "bool SendEntry(")
    assert re.search(r"lots\s*<=\s*0", send), "no entry on a non-positive volume"
    assert re.search(r"stopPrice\s*<=\s*0", send), "no entry without a non-zero stop"
    assert "req.sl" in send


def test_order_send_is_confined_to_the_entry_and_flatten_paths():
    """`OrderSend` may appear only inside `SendEntry()` (the ENTRY path) and `FlattenAll()`
    (the close-only boundary-exit path, as in Risk_Governor.mq5 / News_Guard.mq5). An
    `OrderSend` anywhere else - in OnTick, or inside a signal branch - is a bypass of the
    stop-always wrapper.

    The F4 boundary-exit fix added the close path, so the invariant is about the entry path,
    not about the raw call count (this mirrors test_news_guard_ea.py).
    """
    src = _read()
    spans = [_span(src, "bool SendEntry("), _span(src, "void FlattenAll(")]
    for match in re.finditer(r"OrderSend\s*\(", src):
        assert any(start <= match.start() < end for start, end in spans), \
            "OrderSend outside SendEntry()/FlattenAll() at offset %d" % match.start()
    send = _function(src, "bool SendEntry(")
    assert re.search(r"if\s*\(\s*!\s*OrderSend\s*\(", send), \
        "the send must be guarded, not a bare `return OrderSend(...)`"
    assert "TRADE_RETCODE_DONE" in send, "the retcode must actually be checked"


def test_the_risk_gate_runs_before_any_entry():
    tick = _function(_read(), "void OnTick(")
    assert re.search(r"RiskGateBlocks\s*\(", tick), "OnTick must consult the hard gate"
    assert tick.index("RiskGateBlocks") < tick.index("SendEntry("), \
        "the gate must run before the entry path"


def test_the_ea_reads_no_random_source():
    src = _read()
    for rng in ("MathRand", "rand()", "srand("):
        assert rng not in src, "%s makes the EA non-deterministic" % rng


def test_deinit_releases_its_state():
    deinit = _function(_read(), "void OnDeinit(")
    assert ("AccountInfoDouble(" in deinit) or ("PositionsTotal(" in deinit) or ("Print" in deinit)


# --------------------------------------------------------------------------- (4) F4 boundary-exit


def test_the_ea_declares_a_maximum_holding_period_input():
    """F4. A deterministic maximum holding period is what stops the tester boundary from
    closing the position. Without it the year's winner is a mark-to-market at an arbitrary
    calendar date, not a realised trade."""
    src = _read()
    assert re.search(r"input\s+int\s+InpMaxHoldingBars\s*=\s*\d+\s*;", src), \
        "the EA must declare an InpMaxHoldingBars maximum holding period"


def test_the_ea_has_a_close_only_flatten_path():
    """The exit closes on STRATEGY logic. A close is not an entry: it must not be routed
    through the stop-requiring SendEntry wrapper, and its deal must carry a strategy comment
    rather than the tester's boundary comment."""
    src = _read()
    flatten = _function(src, "void FlattenAll(")
    assert "OrderSend(" in flatten, "the flatten path is the thing that sends the close"
    assert "req.position" in flatten, "a close must name the position it closes"
    assert re.search(r"req\.comment\s*=\s*\w+", flatten), \
        "the close must carry a STRATEGY comment, not the tester's boundary comment"
    # The CODE must never emit the tester's boundary comment. Comments are stripped first, so
    # the EA is free to NAME the trap it guards against without tripping its own gate.
    code = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith("//"))
    assert "end of test" not in code, \
        "the EA must not itself write the tester boundary comment"


def test_the_holding_period_is_measured_in_bars_since_entry():
    src = _read()
    assert re.search(r"POSITION_TIME", src), \
        "the hold age is measured from the position's own open time"
    assert re.search(r"iBarShift\s*\(", src), \
        "the hold age is measured in BARS, not ticks or wall-clock seconds"
    assert re.search(r"held\s*>=\s*InpMaxHoldingBars", src), \
        "the exit fires once the position has been held InpMaxHoldingBars bars"


def test_on_tick_closes_an_overdue_position_before_it_can_be_carried():
    """The exit runs in OnTick and must fire independently of the entry gate: a tripped
    hard limit blocks ENTRIES, it must never block an EXIT. It is consulted before the entry
    path, so a position cannot survive a bar past its maximum holding period."""
    src = _read()
    tick = _function(src, "void OnTick(")
    assert re.search(r"FlattenAll\s*\(", tick), "OnTick must call the close path"
    assert "InpMaxHoldingBars" in src, "the exit is governed by the holding-period input"
    assert tick.index("FlattenAll(") < tick.index("SendEntry("), \
        "the boundary-exit must run before the entry path"


def test_the_holding_period_bound_is_validated_in_oninit():
    src = _read()
    oninit = _function(src, "int OnInit(")
    assert "InpMaxHoldingBars" in oninit, \
        "OnInit must reject a non-positive maximum holding period"
    assert re.search(r"InpMaxHoldingBars\s*<\s*1\b", src)


# --------------------------------------------------------------------------- compile gate (opt-in)

COMPILE_SCRIPT = os.path.expanduser("~/knowledge/mt5-install/compile_mql5.sh")


@pytest.mark.skipif(os.environ.get("MQL5_COMPILE_TESTS") != "1",
                    reason="set MQL5_COMPILE_TESTS=1 to run the Wine/MetaEditor compile")
def test_the_ea_compiles_with_metaeditor():
    """Opt-in: compiling needs the Wine prefix, which is slow and host-memory-bound."""
    import subprocess

    assert os.path.exists(COMPILE_SCRIPT), "compile helper missing: %s" % COMPILE_SCRIPT
    proc = subprocess.run([COMPILE_SCRIPT, EA_PATH], capture_output=True, text=True)
    combined = (proc.stdout or "") + (proc.stderr or "")
    assert proc.returncode == 0, "compile failed (exit %d):\n%s" % (proc.returncode, combined)
    assert ".ex5" in combined, "no .ex5 reported:\n%s" % combined
