"""
TDD contract for SessionBreak's EA surface: mql5/Apex_SessionBreak.mq5 and the registered
`session_break` strategy.

Written BEFORE mql5/Apex_SessionBreak.mq5 exists (TDD iron law). MetaEditor is not on this
suite's path, so this file binds the .mq5 to tested behaviour the only way available:

  1. structural parity — the EA is discovered by the parity harness, carries every mandatory
     INVARIANT/handler, a BOOK-REF provenance line, and routes its single OrderSend through
     SendEntry() (so the stop-always invariant holds structurally);
  2. numeric parity — the session inputs (open_hour / range_bars / atr_mult / hold_bars) and
     the fleet risk caps are READ OUT OF THE .mq5 SOURCE and must equal the Python reference's;
  3. clock discipline — the opening range and the session window must be derived from the
     MT5 bar clock (iTime on the symbol+period, decoded with TimeToStruct), never a wall clock;
  4. the Python reference — registers as 'session_break', exposes valid RiskLimits, round-trips
     its params, never emits a naked entry, and clamps size to its declared max_lot.

Run: pytest tests/test_session_break_ea.py -q
"""
from __future__ import annotations

import os
import re
from typing import List

import pytest

from harness.market import make_bars
from harness.parity import check_ea, discover_eas
from mql5bots import registry
from mql5bots.core import AccountState, Bar, Decision, Position, RiskLimits
from mql5bots.session_break import SessionBreak

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MQL5_DIR = os.path.join(REPO_ROOT, "mql5")
EA_PATH = os.path.join(MQL5_DIR, "Apex_SessionBreak.mq5")
COMPILE_SCRIPT = os.path.expanduser("~/knowledge/mt5-install/compile_mql5.sh")

NAME = "session_break"

# Banned in the EA source exactly as the fleet risk policy bans them.
BANNED_CLAIMS = ("martingale", "averaging down", "recovery lot")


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


# ------------------------------------------------------------------ (1) structural parity


def test_ea_source_exists():
    assert os.path.exists(EA_PATH), "SessionBreak's EA source is missing: %s" % EA_PATH


def test_ea_is_discovered_by_the_parity_harness():
    """Discovery is never a hardcoded list — a new file must appear in it."""
    assert EA_PATH in discover_eas(MQL5_DIR)


def test_ea_passes_the_parity_gate():
    """Every INVARIANT marker, every handler, BOOK-REF, and SendEntry routing."""
    assert check_ea(EA_PATH) == []


def test_ea_declares_a_cap_the_reference_accepts():
    """The shipped EA's declared risk cap must survive the parity comparison."""
    assert check_ea(EA_PATH, reference_limits={"max_risk_per_trade": 0.01}) == []


def test_ea_carries_a_book_ref_provenance_line():
    assert re.search(r"//\s*BOOK-REF:\s*\S+", _source()) is not None


def test_ea_declares_the_required_handlers():
    src = _source()
    for handler in ("int OnInit(", "void OnTick(", "void OnDeinit("):
        assert handler in src, "missing required handler %s" % handler


def test_ea_routes_every_order_send_through_sendeentry():
    src = _source()
    assert "OrderSend(" in src
    assert "SendEntry(" in src
    # Exactly one OrderSend call: the SendEntry() wrapper. Nothing else may place an order,
    # including the time-stop close (which goes through the same wrapper).
    assert src.count("OrderSend(") == 1


def test_ea_checks_the_order_send_retcode():
    """A bare `return OrderSend(req,res);` would place an order without checking fill."""
    src = _source()
    assert "TRADE_RETCODE_DONE" in src, "SendEntry must verify res.retcode"


def test_ea_uses_no_banned_recovery_scheme():
    """Outside an INVARIANT marker (which names the policy on purpose), the source must be
    free of any martingale / averaging-down / recovery-lot scheme — as the parity gate checks."""
    for n, line in enumerate(_source().splitlines(), 1):
        if "INVARIANT:" in line:
            continue
        low = line.lower()
        for banned in BANNED_CLAIMS:
            assert banned not in low, "banned %r at line %d: %s" % (banned, n, line.strip())


def test_ea_hardcodes_no_performance_constant():
    """No fabricated metric: any number the EA reports must be read from the account at runtime."""
    src = _source()
    for pat in (r"\bsharpe\s*=\s*-?\d+\.\d+",
                r"\bwin_?rate\s*=\s*\d+\.\d+",
                r"\blatency\s*=\s*\d+\.\d+"):
        assert re.search(pat, src, re.IGNORECASE) is None, \
            "hardcoded performance constant: %s" % pat


def test_ea_implements_on_deinit_cleanup():
    src = _source()
    body = src.split("void OnDeinit(", 1)[1]
    assert "PrintFormat" in body or "Print(" in body, "OnDeinit must report its teardown"


# ------------------------------------------------------------------ (2) numeric parity


def _reference_params():
    return SessionBreak().params()


def test_session_inputs_match_the_python_reference():
    """The clock inputs are the reference's params(); the EA must ship the same defaults."""
    src = _source()
    ref = _reference_params()
    assert _input_int(src, "InpOpenHour") == int(ref["open_hour"])
    assert _input_int(src, "InpRangeBars") == int(ref["range_bars"])
    assert _input_double(src, "InpAtrMult") == pytest.approx(ref["atr_mult"])
    assert _input_int(src, "InpHoldBars") == int(ref["hold_bars"])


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
    from harness.parity import RiskLimitMismatch
    src = _source()
    wide = src.replace("input double InpMaxRiskPerTrade = 0.01;",
                       "input double InpMaxRiskPerTrade = 0.50;")
    assert wide != src, "fixture replacement must actually change the source"
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "Wide_SessionBreak.mq5")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(wide)
        with pytest.raises(RiskLimitMismatch):
            check_ea(path, reference_limits={"max_risk_per_trade":
                                             SessionBreak().limits.max_risk_per_trade})


# ------------------------------------------------------------------ (3) clock discipline


def test_opening_range_is_derived_from_the_mt5_bar_clock():
    """The session hour must come from a BAR's time (iTime), decoded with TimeToStruct."""
    src = _source()
    assert re.search(r"iTime\s*\(\s*_Symbol\s*,\s*PERIOD_", src), \
        "opening range must be built from iTime(_Symbol, PERIOD_*)"
    assert re.search(r"TimeToStruct\s*\(\s*\w+\s*,\s*\w+\s*\)", src), \
        "session hour must be decoded from the bar time with TimeToStruct into an MqlDateTime"
    # Absence must be checked in CODE, not raw text: the EA's own comment names the MQL4 trap
    # it avoids, so a raw-source check would flag the explanation instead of the defect.
    import os as _o
    import sys as _s
    _s.path.insert(0, _o.path.join(_o.path.dirname(_o.path.dirname(
        _o.path.abspath(__file__))), "tools"))
    from check_mql5 import _blank_noncode
    assert not re.search(r"\bTimeHour\s*\(", _blank_noncode(src)), \
        "TimeHour() is MQL4-only and does not exist in MQL5 -- the compile fails on it"
    assert re.search(r"(?:bool|double)\s+OpeningRange\s*\(", src), \
        "the EA must define an OpeningRange() helper"


def test_session_membership_is_half_open_on_the_bar_hour():
    """start_hour <= hour < end_hour, computed from the bar, mirrors _in_session()."""
    src = _source()
    assert re.search(r"HourOfBar\s*\(", src) or re.search(r"InSession\s*\(", src), \
        "the EA must define a bar-hour / session-membership helper"


def test_ea_blocks_same_session_reentry():
    """No more than one breakout per session direction — the EA must track the session day."""
    src = _source()
    assert re.search(r"g_lastLongDay|g_lastShortDay", src), \
        "the EA must remember the last session day it traded each direction"


# ------------------------------------------------------------------ (4) sizing & stops


def test_ea_sizes_by_risk_and_clamps_to_max_lot_and_margin():
    src = _source()
    assert re.search(r"RiskBasedLots\s*\(", src), "EA must size entries by risk"
    assert re.search(r"MarginCapLots\s*\(", src), "EA must cap size by available margin"
    assert re.search(r"MathMin\s*\(\s*[A-Za-z_][A-Za-z0-9_]*\s*,\s*InpMaxLot\s*\)", src), \
        "risk size must be clamped to InpMaxLot"


def test_ea_never_sends_a_naked_entry():
    """SendEntry() refuses lots<=0 or a non-positive stop price on the entry path."""
    src = _source()
    assert re.search(r"lots\s*<=\s*0\.0\s*\|\|\s*stopPrice\s*<=\s*0\.0", src), \
        "SendEntry must guard lots<=0 || stopPrice<=0"
    assert re.search(r"stopDistance\s*<=\s*0\.0", src), \
        "the entry path must guard a zero stop distance"


# ------------------------------------------------------------------ (5) the Python reference


def test_strategy_registers_under_the_expected_name():
    assert NAME in registry.all_strategies()


def test_strategy_exposes_valid_risk_limits():
    cls = registry.get(NAME)
    assert cls.name == NAME
    assert isinstance(cls.limits, RiskLimits)
    cls.limits.validate()


def test_params_roundtrip():
    s = registry.get(NAME)()
    original = dict(s.params())
    assert original, "params() must expose a non-empty search space"
    s.set_params(original)
    assert s.params() == original
    with pytest.raises(Exception):
        s.set_params({"__no_such_param__": 1.0})


def test_never_returns_a_naked_entry():
    s = registry.get(NAME)()
    acct = AccountState(balance=10_000.0, equity=10_000.0, day_start_equity=10_000.0)
    hist: List[Bar] = []
    for b in make_bars(n=160, seed=4242, regime="chop"):
        d = s.on_bar(b, hist, acct)
        assert isinstance(d, Decision)
        if d.action in ("buy", "sell"):
            assert d.stop is not None, "naked entry on %r" % (b,)
            assert d.lots > 0
        d.validate()
        hist.append(b)


def test_lots_never_exceed_the_declared_max_lot():
    limits = RiskLimits(max_lot=0.02)
    s = SessionBreak(open_hour=8, range_bars=3, atr_mult=1.0, limits=limits)
    acct = AccountState(balance=10_000.0, equity=10_000.0, day_start_equity=10_000.0)
    # Three in-session bars form the opening range, then a close beyond it fires a breakout.
    t0 = 1_760_000_000  # hour 8 of the pinned fixture day
    hist = [Bar(time=t0, open=9.5, high=10.0, low=9.0, close=9.6),
            Bar(time=t0 + 3600, open=9.6, high=10.5, low=9.4, close=10.2),
            Bar(time=t0 + 7200, open=10.2, high=10.3, low=9.3, close=9.8)]
    breakout = Bar(time=t0 + 3 * 3600, open=9.8, high=11.0, low=9.8, close=11.0)
    d = s.on_bar(breakout, hist, acct)
    assert d.action == "buy"
    assert 0.0 < d.lots <= limits.max_lot


# ------------------------------------------------------------------ compile gate (opt-in)


@pytest.mark.skipif(os.environ.get("MQL5_COMPILE_TESTS") != "1",
                    reason="set MQL5_COMPILE_TESTS=1 to run the Wine/MetaEditor compile")
def test_ea_compiles_with_metaeditor():
    """Opt-in: the parent owns and serializes the Wine/MetaEditor compile."""
    import subprocess
    assert os.path.exists(COMPILE_SCRIPT), "compile helper missing: %s" % COMPILE_SCRIPT
    try:
        proc = subprocess.run([COMPILE_SCRIPT, EA_PATH], capture_output=True, text=True,
                              timeout=180)
    except subprocess.TimeoutExpired:
        pytest.fail("compile helper hung for 180s — the Wine prefix is wedged, not the EA")
    combined = (proc.stdout or "") + (proc.stderr or "")
    assert proc.returncode == 0, "compile failed (exit %d):\n%s" % (proc.returncode, combined)
    assert ".ex5" in combined, "no .ex5 reported:\n%s" % combined
